"""ReviewIQ Human Validation module.

Purpose: measure how well the Claude-assigned primary issue matches a HUMAN's independent, blinded label on a
100-review sample, with the human labels as the reference.

Design rules (enforced in code, see tests/test_validation.py):
  * The blind items file (items) and the AI key file are separate. The server never sends the key to the browser
    until the human has answered all items AND pressed Lock.
  * Star ratings, recommend flags, keyword-rule tags and Claude's labels are never part of an item.
  * This module never creates, guesses or simulates human labels. Only POST /api/validate/answer writes them.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import random
import time
from collections import Counter, defaultdict
from pathlib import Path

import rootcause

HERE = Path(__file__).parent
VAL_DIR = HERE / "results" / "validation"
LABELS_FILE = HERE / "results" / "labels" / "ai_root_cause_labels.json"

SEED = 20261107          # fixed seed: the same labels file always yields the same 100 reviews
N_ITEMS = 100
FLOOR_PER_CATEGORY = 5   # minimum reviews per AI category (or all of them if fewer exist)
NONE = "none_unclear"
NONE_DEF = ("No real complaint, or the text is too unclear to tell what the problem is "
            "(e.g. the review is actually positive, or only talks about something unrelated).")
CATEGORIES: dict[str, str] = {**rootcause.ISSUES, NONE: NONE_DEF}   # the 13 existing issues + 1 escape option
LOW_N = 10               # categories with fewer human-labeled reviews than this are flagged "unreliable"


# --------------------------------------------------------------------------- sampling
def ai_category(label: dict) -> str:
    """Map a stored Claude label onto the human option set.
    Claude's own `text_supports=false` flag (review does not describe a problem) == the human 'no complaint/unclear' option."""
    if not label.get("text_supports", True):
        return NONE
    return label["primary_issue"]


def allocate(sizes: dict[str, int], n: int, floor: int) -> dict[str, int]:
    """Floor per category (capped by availability), remainder proportional to category size (largest remainder)."""
    alloc = {k: min(v, floor) for k, v in sizes.items()}
    while sum(alloc.values()) > n:               # only if floor*categories > n
        k = max(alloc, key=lambda x: alloc[x]); alloc[k] -= 1
    room = {k: sizes[k] - alloc[k] for k in sizes}
    left = n - sum(alloc.values())
    pool = sum(room.values())
    if left > 0 and pool > 0:
        quota = {k: left * room[k] / pool for k in sizes}
        for k in sizes:
            alloc[k] += min(room[k], int(quota[k]))
        rem = sorted(sizes, key=lambda k: (-(quota[k] - int(quota[k])), k))
        i = 0
        while sum(alloc.values()) < n and i < 10 * len(rem):
            k = rem[i % len(rem)]; i += 1
            if alloc[k] < sizes[k]:
                alloc[k] += 1
    return alloc


def build_set(reviews: dict[int, dict], labels: dict[int, dict], seed: int = SEED, n: int = N_ITEMS,
              floor: int = FLOOR_PER_CATEGORY) -> tuple[list[dict], dict]:
    """reviews: id -> {cls,title,text,...}; labels: id -> Claude label. Returns (blind_items, key)."""
    groups: dict[str, list[int]] = defaultdict(list)
    for rid in sorted(labels):
        if rid in reviews and labels[rid].get("primary_issue") in rootcause.ISSUES:
            groups[ai_category(labels[rid])].append(rid)
    sizes = {k: len(v) for k, v in groups.items()}
    alloc = allocate(sizes, n, floor)
    rng = random.Random(seed)
    chosen = []
    for k in sorted(groups):                       # sorted => independent of dict/insertion order
        for rid in rng.sample(groups[k], alloc[k]):
            chosen.append((rid, k))
    rng.shuffle(chosen)                            # presentation order is random, not grouped by category
    items, key_items = [], []
    for i, (rid, k) in enumerate(chosen, 1):
        r, lb = reviews[rid], labels[rid]
        items.append({"id": rid, "order": i, "cls": r["cls"], "title": r["title"], "text": r["text"]})
        key_items.append({"id": rid, "ai_category": k, "ai_primary": lb["primary_issue"], "ai_secondary": lb.get("secondary_issue"),
                          "ai_text_supports": bool(lb.get("text_supports", True)), "ai_specific_problem": lb.get("specific_problem"),
                          "stratum": k, "weight": sizes[k] / alloc[k]})
    key = {"meta": {"seed": seed, "n": len(items), "floor_per_category": floor, "pool_size": sum(sizes.values()),
                    "pool_by_category": dict(sorted(sizes.items())), "allocation": dict(sorted(alloc.items())),
                    "created": time.strftime("%Y-%m-%d %H:%M:%S")}, "items": key_items}
    return items, key


def set_hash(items: list[dict]) -> str:
    return hashlib.sha256(json.dumps([[i["id"], i["text"]] for i in items]).encode()).hexdigest()[:16]


# --------------------------------------------------------------------------- storage
class Store:
    """File-backed state. `directory` is overridable so tests never touch the real human labels."""

    def __init__(self, directory: Path = VAL_DIR):
        self.dir = Path(directory)
        self.items_f, self.key_f = self.dir / "validation_items.json", self.dir / "validation_ai_key.json"
        self.state_f = self.dir / "human_state.json"
        self.export_dir = self.dir / "exports"

    def exists(self) -> bool:
        return self.items_f.exists() and self.key_f.exists()

    def items(self) -> list[dict]:
        return json.loads(self.items_f.read_text())

    def state(self) -> dict:
        if self.state_f.exists():
            return json.loads(self.state_f.read_text())
        return {"answers": {}, "locked": False, "locked_at": None, "started": time.strftime("%Y-%m-%d %H:%M:%S"),
                "set_hash": set_hash(self.items())}

    def save(self, st: dict) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = self.state_f.with_suffix(".tmp")
        tmp.write_text(json.dumps(st, indent=1))
        tmp.replace(self.state_f)

    # ---- the only way human answers are created
    def answer(self, rid: int, label: str, note: str = "") -> dict:
        st = self.state()
        if st["locked"]:
            raise Locked("answers are locked")
        if rid not in {i["id"] for i in self.items()}:
            raise ValueError("unknown review id")
        if label not in CATEGORIES:
            raise ValueError("unknown category")
        st["answers"][str(rid)] = {"label": label, "note": (note or "")[:500], "at": time.strftime("%Y-%m-%d %H:%M:%S")}
        self.save(st)
        return st

    def clear(self, rid: int) -> dict:
        st = self.state()
        if st["locked"]:
            raise Locked("answers are locked")
        st["answers"].pop(str(rid), None)
        self.save(st)
        return st

    def lock(self) -> dict:
        st = self.state()
        ids = {str(i["id"]) for i in self.items()}
        if st["locked"]:
            return st
        missing = ids - set(st["answers"])
        if missing:
            raise ValueError(f"{len(missing)} reviews are still unanswered")
        st["locked"], st["locked_at"] = True, time.strftime("%Y-%m-%d %H:%M:%S")
        self.save(st)
        self.write_exports()
        return st

    # ---- evaluation (only after lock)
    def pairs(self) -> list[dict]:
        st = self.state()
        if not st["locked"]:
            raise Locked("evaluation is available only after all answers are locked")
        key = {k["id"]: k for k in json.loads(self.key_f.read_text())["items"]}
        out = []
        for it in self.items():
            a, k = st["answers"][str(it["id"])], key[it["id"]]
            out.append({**it, "human": a["label"], "note": a["note"], **{x: k[x] for x in
                        ("ai_category", "ai_primary", "ai_secondary", "ai_specific_problem", "weight")}})
        return out

    def report(self) -> dict:
        key_meta = json.loads(self.key_f.read_text())["meta"]
        rep = evaluate(self.pairs())
        rep["sampling"] = key_meta
        rep["locked_at"] = self.state()["locked_at"]
        return rep

    def write_exports(self) -> dict[str, str]:
        files = exports(self.report(), self.pairs(), self.state())
        self.export_dir.mkdir(parents=True, exist_ok=True)
        for name, text in files.items():
            (self.export_dir / name).write_text(text, encoding="utf-8")
        return files

    def human_labels_csv(self) -> str:
        """Human-only export. Safe before lock (contains no AI information)."""
        st = self.state()
        rows = [[i["id"], i["order"], st["answers"][str(i["id"])]["label"], st["answers"][str(i["id"])]["note"],
                 st["answers"][str(i["id"])]["at"]] for i in self.items() if str(i["id"]) in st["answers"]]
        return _csv(["review_id", "presentation_order", "human_label", "note", "labeled_at"], rows)


class Locked(Exception):
    pass


# --------------------------------------------------------------------------- metrics (pure python, no sklearn)
def _f(x, nd=4):
    return None if x is None else round(x, nd)


def kappa(pairs: list[tuple[str, str]]) -> float | None:
    n = len(pairs)
    if not n:
        return None
    po = sum(h == a for h, a in pairs) / n
    hc, ac = Counter(h for h, _ in pairs), Counter(a for _, a in pairs)
    pe = sum(hc[c] * ac[c] for c in hc) / (n * n)
    return None if pe >= 1 else (po - pe) / (1 - pe)


def kappa_band(k: float | None) -> str:
    if k is None:
        return "undefined"
    for lim, name in ((0, "poor (worse than chance)"), (0.2, "slight"), (0.4, "fair"), (0.6, "moderate"), (0.8, "substantial")):
        if k <= lim:
            return name
    return "almost perfect"


def evaluate(rows: list[dict], boot: int = 2000, seed: int = 7, categories=None) -> dict:
    """rows need: human, ai_category, weight (+ text/ids for examples). Human = reference."""
    n = len(rows)
    pr = [(r["human"], r["ai_category"]) for r in rows]
    cats = [c for c in (categories or CATEGORIES) if any(h == c or a == c for h, a in pr)]
    cm = {h: {a: 0 for a in cats} for h in cats}
    for h, a in pr:
        cm[h][a] += 1
    hc, ac = Counter(h for h, _ in pr), Counter(a for _, a in pr)
    per = []
    for c in cats:
        tp = cm[c][c]
        p = tp / ac[c] if ac[c] else None
        r = tp / hc[c] if hc[c] else None
        f1 = 2 * p * r / (p + r) if p is not None and r is not None and (p + r) > 0 else (0.0 if p is not None and r is not None else None)
        per.append({"issue": c, "human_n": hc[c], "ai_n": ac[c], "matches": tp,
                    "agreement": _f(r),                 # of reviews the human put in this issue, share Claude also did
                    "precision": _f(p), "recall": _f(r), "f1": _f(f1), "low_n": hc[c] < LOW_N})
    agree = sum(h == a for h, a in pr) / n
    k = kappa(pr)
    rng = random.Random(seed)
    ks = sorted(x for x in (kappa([pr[rng.randrange(n)] for _ in range(n)]) for _ in range(boot)) if x is not None)
    ci = [_f(ks[int(0.05 * len(ks))]), _f(ks[int(0.95 * len(ks)) - 1])] if ks else None
    ba = sorted(sum(h == a for h, a in s) / n for s in ([pr[rng.randrange(n)] for _ in range(n)] for _ in range(boot)))
    f1s = [x["f1"] for x in per if x["human_n"] > 0 and x["f1"] is not None]
    wsum = sum(r["weight"] for r in rows)
    wagree = sum(r["weight"] for r in rows if r["human"] == r["ai_category"]) / wsum
    lenient = sum(bool(r["human"] == r["ai_category"] or (r.get("ai_secondary") and r["human"] == r["ai_secondary"])) for r in rows) / n
    dis = [r for r in rows if r["human"] != r["ai_category"]]
    pairc = Counter((r["human"], r["ai_category"]) for r in dis)
    examples = [{"id": r["id"], "cls": r["cls"], "title": r["title"], "text": r["text"], "human": r["human"],
                 "ai": r["ai_category"], "ai_secondary": r["ai_secondary"], "ai_specific_problem": r["ai_specific_problem"],
                 "human_matches_ai_secondary": bool(r.get("ai_secondary") and r["human"] == r["ai_secondary"]), "note": r["note"],
                 "pair_count": pairc[(r["human"], r["ai_category"])]}
                for r in sorted(dis, key=lambda r: (-pairc[(r["human"], r["ai_category"])], r["human"], r["ai_category"], r["id"]))]
    return {
        "n": n, "agreement": _f(agree), "agreement_ci90": [_f(ba[int(0.05 * boot)]), _f(ba[int(0.95 * boot) - 1])],
        "agreement_weighted": _f(wagree), "agreement_lenient_secondary": _f(lenient),
        "kappa": _f(k), "kappa_ci90": ci, "kappa_band": kappa_band(k),
        "macro_f1": _f(sum(f1s) / len(f1s)) if f1s else None,
        "weighted_f1": _f(sum(x["f1"] * x["human_n"] for x in per if x["f1"] is not None) / n),
        "per_issue": per, "categories": cats, "confusion": cm,
        "top_confusions": [{"human": h, "ai": a, "n": c} for (h, a), c in pairc.most_common(10)],
        "disagreements": examples, "n_disagreements": len(dis),
    }


# --------------------------------------------------------------------------- CSV
def _csv(head: list[str], rows: list[list]) -> str:
    b = io.StringIO()
    w = csv.writer(b, lineterminator="\n")
    w.writerow(head)
    w.writerows(rows)
    return b.getvalue()


def exports(rep: dict, pairs: list[dict], st: dict) -> dict[str, str]:
    per = _csv(["issue", "human_n", "ai_n", "matches", "agreement_share_of_human_labels", "precision", "recall", "f1", "low_sample_flag"],
               [[p["issue"], p["human_n"], p["ai_n"], p["matches"], p["agreement"], p["precision"], p["recall"], p["f1"], p["low_n"]]
                for p in rep["per_issue"]])
    summ = _csv(["metric", "value"], [
        ["n_reviews", rep["n"]], ["overall_agreement", rep["agreement"]], ["agreement_ci90_low", rep["agreement_ci90"][0]],
        ["agreement_ci90_high", rep["agreement_ci90"][1]], ["agreement_population_weighted", rep["agreement_weighted"]],
        ["agreement_lenient_incl_ai_secondary", rep["agreement_lenient_secondary"]], ["cohens_kappa", rep["kappa"]],
        ["kappa_ci90_low", rep["kappa_ci90"][0] if rep["kappa_ci90"] else None],
        ["kappa_ci90_high", rep["kappa_ci90"][1] if rep["kappa_ci90"] else None], ["kappa_interpretation", rep["kappa_band"]],
        ["macro_f1", rep["macro_f1"]], ["weighted_f1", rep["weighted_f1"]], ["seed", rep["sampling"]["seed"]],
        ["locked_at", rep["locked_at"]]])
    cats = rep["categories"]
    cmx = _csv(["human_label \\ ai_label"] + cats, [[h] + [rep["confusion"][h][a] for a in cats] for h in cats])
    dis = _csv(["review_id", "class", "human_label", "ai_label", "ai_secondary", "human_matches_ai_secondary", "ai_specific_problem",
                "human_note", "title", "text"],
               [[d["id"], d["cls"], d["human"], d["ai"], d["ai_secondary"], d["human_matches_ai_secondary"], d["ai_specific_problem"],
                 d["note"], d["title"], d["text"]] for d in rep["disagreements"]])
    paired = _csv(["review_id", "presentation_order", "human_label", "ai_label", "agree", "ai_secondary", "sampling_weight", "human_note"],
                  [[p["id"], p["order"], p["human"], p["ai_category"], p["human"] == p["ai_category"], p["ai_secondary"],
                    round(p["weight"], 4), p["note"]] for p in pairs])
    human = _csv(["review_id", "presentation_order", "human_label", "note", "labeled_at"],
                 [[p["id"], p["order"], p["human"], p["note"], st["answers"][str(p["id"])]["at"]] for p in pairs])
    return {"human_labels.csv": human, "evaluation_summary.csv": summ, "evaluation_by_issue.csv": per,
            "confusion_matrix.csv": cmx, "disagreements.csv": dis, "paired_labels.csv": paired}
