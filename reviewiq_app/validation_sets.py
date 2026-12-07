"""Generic blinded validation sets (additive to validation.py, which stays untouched in behaviour).

Two kinds of set use this layer:
  * "rediagnostic": a DIAGNOSTIC re-label of reviews whose original human label looked inconsistent with the text, mixed with
    control reviews the human already agreed on. NOT independent validation and NOT a replacement for the original result.
  * "fresh": an independent validation set labeled under the v2 instructions, scored against criteria frozen BEFORE labeling.

Files per set (directory): schema.json, items.json (blind), key.json (sealed until lock), human_state.json, exports/.
The module never creates a human label; only Store.answer() (called from the labeling UI) writes answers.
"""
from __future__ import annotations

import json
import math
import time
from collections import Counter
from pathlib import Path

import validation as V
from validation import Locked, _csv, kappa

HERE = Path(__file__).parent


def wilson90(k: int, n: int, z: float = 1.645) -> list[float] | None:
    if not n:
        return None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(c - h, 4), round(c + h, 4)]


class SetStore:
    def __init__(self, directory: Path):
        self.dir = Path(directory)
        self.schema_f, self.items_f, self.key_f = self.dir / "schema.json", self.dir / "items.json", self.dir / "key.json"
        self.state_f, self.export_dir = self.dir / "human_state.json", self.dir / "exports"

    # ---- loading
    def exists(self) -> bool:
        return self.schema_f.exists() and self.items_f.exists() and self.key_f.exists()

    def schema(self) -> dict:
        return json.loads(self.schema_f.read_text())

    def items(self) -> list[dict]:
        return json.loads(self.items_f.read_text())

    def key(self) -> dict:
        return json.loads(self.key_f.read_text())

    def state(self) -> dict:
        if self.state_f.exists():
            return json.loads(self.state_f.read_text())
        return {"answers": {}, "locked": False, "locked_at": None, "started": time.strftime("%Y-%m-%d %H:%M:%S"),
                "set_hash": V.set_hash(self.items())}

    def save(self, st: dict) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = self.state_f.with_suffix(".tmp")
        tmp.write_text(json.dumps(st, indent=1))
        tmp.replace(self.state_f)

    # ---- the only way human answers are created
    def answer(self, rid: int, label: str, secondary: str | None = None, note: str = "") -> dict:
        st, sc = self.state(), self.schema()
        if st["locked"]:
            raise Locked("answers are locked")
        if rid not in {i["id"] for i in self.items()}:
            raise ValueError("unknown review id")
        keys = {c["key"] for c in sc["categories"]}
        if label not in keys:
            raise ValueError("unknown category")
        if secondary and (not sc.get("allow_secondary") or secondary not in keys or secondary in (label, sc["none_key"])):
            raise ValueError("invalid secondary category")
        st["answers"][str(rid)] = {"label": label, "secondary": secondary or None, "note": (note or "")[:500],
                                   "at": time.strftime("%Y-%m-%d %H:%M:%S")}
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
        if st["locked"]:
            return st
        missing = {str(i["id"]) for i in self.items()} - set(st["answers"])
        if missing:
            raise ValueError(f"{len(missing)} reviews are still unanswered")
        st["locked"], st["locked_at"] = True, time.strftime("%Y-%m-%d %H:%M:%S")
        self.save(st)
        self.write_exports()
        return st

    # ---- evaluation (after lock only)
    def rows(self) -> list[dict]:
        st = self.state()
        if not st["locked"]:
            raise Locked("evaluation is available only after all answers are locked")
        key = {k["id"]: k for k in self.key()["items"]}
        out = []
        for it in self.items():
            a = st["answers"][str(it["id"])]
            out.append({**it, **key[it["id"]], "human": a["label"], "human_secondary": a["secondary"], "note": a["note"], "at": a["at"]})
        return out

    def report(self) -> dict:
        sc = self.schema()
        rows = self.rows()
        rep = (report_rediagnostic if sc["kind"] == "rediagnostic" else report_fresh)(rows, sc, self.key()["meta"])
        rep.update(kind=sc["kind"], title=sc["title"], locked_at=self.state()["locked_at"], meta=self.key()["meta"])
        return rep

    def exports(self) -> dict[str, str]:
        rep, rows = self.report(), self.rows()
        return (exports_rediagnostic if rep["kind"] == "rediagnostic" else exports_fresh)(rep, rows, self.state())

    def write_exports(self) -> None:
        self.export_dir.mkdir(parents=True, exist_ok=True)
        for n, t in self.exports().items():
            (self.export_dir / n).write_text(t, encoding="utf-8")

    def human_labels_csv(self) -> str:
        st = self.state()
        rows = [[i["id"], i["order"], st["answers"][str(i["id"])]["label"], st["answers"][str(i["id"])]["secondary"] or "",
                 st["answers"][str(i["id"])]["note"], st["answers"][str(i["id"])]["at"]]
                for i in self.items() if str(i["id"]) in st["answers"]]
        return _csv(["review_id", "presentation_order", "human_label", "human_secondary", "note", "labeled_at"], rows)


# --------------------------------------------------------------------------- fresh validation (hierarchical)
def _fam(sc: dict) -> dict[str, str | None]:
    return {c["key"]: (c["family"] or sc["family_order"][-1]) for c in sc["categories"]}   # no-complaint option belongs to the last family


def report_fresh(rows: list[dict], sc: dict, meta: dict) -> dict:
    fam = _fam(sc)
    fam_order = sc["family_order"]
    det_order = [c["key"] for c in sc["categories"]]
    main = [r for r in rows if not r.get("repeat_of")]
    reps = [r for r in rows if r.get("repeat_of")]

    def level(rs, which):
        out = []
        for r in rs:
            h, a = (r["human"], r["ai_primary"]) if which == "detail" else (fam[r["human"]], fam[r["ai_primary"]])
            out.append({**r, "human": h, "ai_category": a, "weight": 1.0,
                        "ai_secondary": r["ai_secondary"] if which == "detail" else None})
        return out

    fam_rep = V.evaluate(level(main, "family"), categories=fam_order)
    det_rep = V.evaluate(level(main, "detail"), categories=det_order)
    n = len(main)
    k = round(fam_rep["agreement"] * n)
    cr = meta["criteria"]   # frozen in the protocol commit, copied into the key at build time
    lo = wilson90(k, n)
    crit = {"family_agreement": fam_rep["agreement"], "family_agreement_min": cr["family_agreement_min"],
            "family_agreement_pass": fam_rep["agreement"] >= cr["family_agreement_min"],
            "family_agreement_wilson90": lo, "wilson90_lower_min": cr["family_wilson90_lower_min"],
            "wilson90_lower_pass": lo[0] >= cr["family_wilson90_lower_min"]}
    crit["overall_pass"] = crit["family_agreement_pass"] and crit["wilson90_lower_pass"]
    # complaint gate (reported, not a criterion)
    gate = Counter((r["human"] != sc["none_key"], r["ai_primary"] != sc["none_key"]) for r in main)
    # AI confidence split (descriptive)
    conf = {}
    for c in ("high", "low"):
        sub = [r for r in main if r.get("ai_confidence") == c]
        conf[c] = {"n": len(sub), "family_agreement": round(sum(fam[r["human"]] == fam[r["ai_primary"]] for r in sub) / len(sub), 4) if sub else None}
    # intra-rater consistency on repeated reviews
    first = {r["id"]: r for r in main}
    rp = [(first[r["repeat_of"]], r) for r in reps]
    intra = {"n": len(rp), "detail_same": sum(a["human"] == b["human"] for a, b in rp), "family_same": sum(fam[a["human"]] == fam[b["human"]] for a, b in rp),
             "pairs": [{"id": a["id"], "first": a["human"], "second": b["human"]} for a, b in rp]}
    return {"n": n, "criteria": crit, "family": fam_rep, "detail": det_rep, "complaint_gate": {"human_yes_ai_yes": gate[(True, True)],
            "human_yes_ai_no": gate[(True, False)], "human_no_ai_yes": gate[(False, True)], "human_no_ai_no": gate[(False, False)]},
            "by_ai_confidence": conf, "intra_rater": intra,
            "ai_secondary_lenient_detail": det_rep["agreement_lenient_secondary"]}


def exports_fresh(rep: dict, rows: list[dict], st: dict) -> dict[str, str]:
    c, f, d = rep["criteria"], rep["family"], rep["detail"]
    summ = _csv(["metric", "value"], [
        ["n_reviews_scored", rep["n"]], ["family_agreement", f["agreement"]], ["family_agreement_wilson90_low", c["family_agreement_wilson90"][0]],
        ["family_agreement_wilson90_high", c["family_agreement_wilson90"][1]], ["criterion_family_agreement_min", c["family_agreement_min"]],
        ["criterion_family_agreement_pass", c["family_agreement_pass"]], ["criterion_wilson90_lower_min", c["wilson90_lower_min"]],
        ["criterion_wilson90_lower_pass", c["wilson90_lower_pass"]], ["criteria_overall_pass", c["overall_pass"]],
        ["family_kappa", f["kappa"]], ["family_kappa_ci90_low", f["kappa_ci90"][0] if f["kappa_ci90"] else None],
        ["family_kappa_ci90_high", f["kappa_ci90"][1] if f["kappa_ci90"] else None], ["family_macro_f1", f["macro_f1"]],
        ["detail_agreement", d["agreement"]], ["detail_agreement_ci90_low", d["agreement_ci90"][0]], ["detail_agreement_ci90_high", d["agreement_ci90"][1]],
        ["detail_kappa", d["kappa"]], ["detail_macro_f1", d["macro_f1"]], ["detail_agreement_lenient_secondary", d["agreement_lenient_secondary"]],
        ["intra_rater_family_same", f"{rep['intra_rater']['family_same']}/{rep['intra_rater']['n']}"],
        ["intra_rater_detail_same", f"{rep['intra_rater']['detail_same']}/{rep['intra_rater']['n']}"],
        ["protocol_commit", rep["meta"].get("protocol_commit")], ["seed", rep["meta"].get("seed")], ["locked_at", rep["locked_at"]]])
    def per(x):
        return _csv(["category", "human_n", "ai_n", "matches", "precision", "recall", "f1", "low_sample_flag"],
                    [[p["issue"], p["human_n"], p["ai_n"], p["matches"], p["precision"], p["recall"], p["f1"], p["low_n"]] for p in x["per_issue"]])
    def cm(x):
        cats = x["categories"]
        return _csv(["human \\ ai"] + cats, [[h] + [x["confusion"][h][a] for a in cats] for h in cats])
    fam = _fam_from_rows(rows)
    dis = _csv(["review_id", "class", "human_detail", "ai_detail", "human_family", "ai_family", "ai_secondary", "ai_confidence", "human_note", "title", "text"],
               [[r["id"], r["cls"], r["human"], r["ai_primary"], fam[r["human"]], fam[r["ai_primary"]], r["ai_secondary"], r.get("ai_confidence"),
                 r["note"], r["title"], r["text"]] for r in rows if not r.get("repeat_of") and r["human"] != r["ai_primary"]])
    paired = _csv(["review_id", "presentation_order", "human_detail", "ai_detail", "human_family", "ai_family", "family_agree", "detail_agree",
                   "human_secondary", "ai_secondary", "ai_confidence", "repeat_of", "note"],
                  [[r["id"], r["order"], r["human"], r["ai_primary"], fam[r["human"]], fam[r["ai_primary"]], fam[r["human"]] == fam[r["ai_primary"]],
                    r["human"] == r["ai_primary"], r["human_secondary"], r["ai_secondary"], r.get("ai_confidence"), r.get("repeat_of"), r["note"]] for r in rows])
    human = _csv(["review_id", "presentation_order", "human_label", "human_secondary", "note", "labeled_at", "repeat_of"],
                 [[r["id"], r["order"], r["human"], r["human_secondary"], r["note"], r["at"], r.get("repeat_of")] for r in rows])
    return {"human_labels.csv": human, "evaluation_summary.csv": summ, "family_by_category.csv": per(f), "detail_by_category.csv": per(d),
            "confusion_family.csv": cm(f), "confusion_detail.csv": cm(d), "disagreements.csv": dis, "paired_labels.csv": paired}


def _fam_from_rows(rows):  # family lookup from the schema stored next to the rows' set; resolved via DETAIL_FAMILY
    import rootcause_v2 as R
    return R.DETAIL_FAMILY


# --------------------------------------------------------------------------- rediagnostic
def report_rediagnostic(rows: list[dict], sc: dict, meta: dict) -> dict:
    def block(rs):
        n = len(rs)
        return {"n": n, "same_as_original_human": sum(r["human"] == r["original_human"] for r in rs),
                "matches_ai": sum(r["human"] == r["ai_category"] for r in rs),
                "original_matched_ai": sum(r["original_human"] == r["ai_category"] for r in rs),
                "changed_to_ai": sum(r["human"] != r["original_human"] and r["human"] == r["ai_category"] for r in rs),
                "changed_to_other": sum(r["human"] != r["original_human"] and r["human"] != r["ai_category"] for r in rs)}
    flagged = [r for r in rows if r["group"] == "flagged"]
    ctrl = [r for r in rows if r["group"] == "control"]
    return {"n": len(rows), "flagged": block(flagged), "control": block(ctrl),
            "changes": [{"id": r["id"], "group": r["group"], "original": r["original_human"], "relabel": r["human"], "ai": r["ai_category"],
                         "title": r["title"], "text": r["text"], "note": r["note"]} for r in rows if r["human"] != r["original_human"]]}


def exports_rediagnostic(rep: dict, rows: list[dict], st: dict) -> dict[str, str]:
    pairs = _csv(["review_id", "group", "original_human_label", "relabel", "ai_label", "relabel_same_as_original", "relabel_matches_ai", "note"],
                 [[r["id"], r["group"], r["original_human"], r["human"], r["ai_category"], r["human"] == r["original_human"],
                   r["human"] == r["ai_category"], r["note"]] for r in rows])
    f, c = rep["flagged"], rep["control"]
    summ = _csv(["metric", "flagged", "control"], [[k, f[k], c[k]] for k in f])
    return {"rediagnostic_pairs.csv": pairs, "rediagnostic_summary.csv": summ,
            "human_labels.csv": _csv(["review_id", "relabel", "note", "labeled_at"], [[r["id"], r["human"], r["note"], r["at"]] for r in rows])}
