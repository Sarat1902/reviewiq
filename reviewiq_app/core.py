"""ReviewIQ core: CSV loading/validation, keyword rules, stratified sampling.

Pure Python (stdlib only) so it is easy to test without an API key.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import random
import re
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).parent
OTHER = "Other negative (no keyword match)"
NONE = "No complaint keyword found"
CATS = ["Sizing & fit", "Quality", "Comfort", "Price & value"]

COL_ALIASES = {
    "text": ["review text", "review", "text", "reviewtext", "body", "content", "comment"],
    "title": ["title", "review title", "headline", "summary"],
    "rating": ["rating", "stars", "star rating", "score"],
    "rec": ["recommended ind", "recommended", "recommend", "would recommend"],
    "dept": ["department name", "department", "category", "product category"],
    "cls": ["class name", "class", "product class", "subcategory", "type"],
    "item": ["clothing id", "product id", "item id"],
    "age": ["age"],
    "fb": ["positive feedback count", "helpful", "helpful votes", "positive feedback"],
}

_MD_ESC = re.compile(r"\\([!\"'.,()\-*_#&$+:;?<>=@\[\]])")


def load_rules(path: Path | None = None) -> dict[str, list[str]]:
    p = path or (HERE / "rules.json")
    rules = json.loads(p.read_text())
    override = HERE / "out" / "rules_override.json"
    if path is None and override.exists():
        ov = json.loads(override.read_text())
        for cat, kws in rules.items():
            kws = [k for k in kws if k not in set(ov.get("remove", {}).get(cat, []))]
            kws += [k for k in ov.get("add", {}).get(cat, []) if k not in kws]
            rules[cat] = kws
    return rules


class DatasetError(ValueError):
    pass


def load_csv_text(text: str) -> tuple[list[dict], dict]:
    """Parse CSV text into review dicts + a data-quality report.

    Raises DatasetError with a human-readable message if required columns are
    missing. Rows with an invalid rating are excluded and counted.
    """
    if text.startswith("\ufeff"):
        text = text[1:]
    rows = list(csv.reader(io.StringIO(text, newline="")))
    rows = [r for r in rows if r and not (len(r) == 1 and r[0] == "")]
    if len(rows) < 2:
        raise DatasetError("CSV has no data rows.")
    hdr = [h.strip() for h in rows[0]]
    low = [h.lower() for h in hdr]
    col = {}
    for k, aliases in COL_ALIASES.items():
        col[k] = next((i for i, h in enumerate(low) if h in aliases), -1)
    missing = [n for k, n in (("rating", "rating"), ("text", "review text")) if col[k] < 0]
    if missing:
        raise DatasetError(f"Missing required column(s): {', '.join(missing)}. Found: {', '.join(hdr)}")

    dq = dict(raw_rows=len(rows) - 1, bad_width=0, bad_rating=0, missing_text=0, dup_text=0)
    seen: set[str] = set()
    out: list[dict] = []

    def g(r, k):
        i = col[k]
        return r[i].strip() if i >= 0 and i < len(r) else ""

    for n, r in enumerate(rows[1:], start=1):
        if len(r) != len(hdr):
            dq["bad_width"] += 1
        try:
            rating = int(float(g(r, "rating")))
        except ValueError:
            rating = 0
        if not 1 <= rating <= 5:
            dq["bad_rating"] += 1
            continue
        text = _MD_ESC.sub(r"\1", g(r, "text"))
        title = _MD_ESC.sub(r"\1", g(r, "title"))
        if not text:
            dq["missing_text"] += 1
        else:
            key = text.lower()
            if key in seen:
                dq["dup_text"] += 1
            seen.add(key)
        rec_raw = g(r, "rec")
        out.append(dict(
            id=n, rating=rating, title=title, text=text,
            rec=None if rec_raw == "" else int(rec_raw in ("1", "true", "True", "yes", "Yes")),
            item=g(r, "item"), dept=g(r, "dept") or "(missing)", cls=g(r, "cls") or "(missing)",
            fb=int(g(r, "fb") or 0) if g(r, "fb").lstrip("-").isdigit() else 0,
        ))
    dq["used_rows"] = len(out)
    dq["columns"] = hdr
    dq["has_dept"] = col["dept"] >= 0
    if not out:
        raise DatasetError("No rows with a valid 1-5 rating.")
    return out, dq


def load_csv_file(path: Path) -> tuple[list[dict], dict]:
    return load_csv_text(Path(path).read_text(encoding="utf-8", errors="replace"))


def rule_tags(d: dict, rules: dict[str, list[str]]) -> tuple[list[str], dict[str, list[str]]]:
    """Mirror of the dashboard's JavaScript rules. Returns (categories, hits)."""
    hay = f"{d['title']} . {d['text']}".lower()
    comps: list[str] = []
    hits: dict[str, list[str]] = {}
    if len(hay.strip()) > 2:
        for c, kws in rules.items():
            h = [k for k in kws if k in hay]
            if h:
                comps.append(c)
                hits[c] = h
    if not comps and len(hay.strip()) > 2 and d["rating"] <= 2:
        comps.append(OTHER)
    if not comps:
        comps.append(NONE)
    return comps, hits


def annotate(data: list[dict], rules: dict[str, list[str]]) -> None:
    for d in data:
        d["rule_cats"], d["rule_hits"] = rule_tags(d, rules)


def stratified_sample(data: list[dict], n_total: int, seed: int = 7) -> list[dict]:
    """Sample with strata = rating x (any keyword-rule match). Equal allocation
    across non-empty strata (capped by stratum size); each sampled row gets a
    `weight` = stratum population / stratum sample so population estimates
    can be recovered. Only reviews with text are eligible."""
    rng = random.Random(seed)
    strata: dict[tuple, list[dict]] = defaultdict(list)
    for d in data:
        if not d["text"]:
            continue
        flagged = any(c in CATS for c in d["rule_cats"])
        strata[(d["rating"], flagged)].append(d)
    if not strata:
        raise DatasetError("No reviews with text to sample.")
    keys = sorted(strata)
    alloc = {k: 0 for k in keys}
    remaining = min(n_total, sum(len(v) for v in strata.values()))
    open_keys = set(keys)
    while remaining > 0 and open_keys:  # water-filling equal allocation
        share = max(1, remaining // len(open_keys))
        for k in sorted(open_keys):
            take = min(share, len(strata[k]) - alloc[k], remaining)
            alloc[k] += take
            remaining -= take
            if alloc[k] >= len(strata[k]):
                open_keys.discard(k)
            if remaining <= 0:
                break
    sample = []
    for k in keys:
        if alloc[k] == 0:
            continue
        pick = rng.sample(strata[k], alloc[k])
        w = len(strata[k]) / alloc[k]
        for d in pick:
            sample.append({**d, "weight": w, "stratum": f"{k[0]}*/{'rule-hit' if k[1] else 'no-rule-hit'}"})
    rng.shuffle(sample)
    return sample


def text_hash(d: dict) -> str:
    return hashlib.sha1(f"{d['title']}\n{d['text']}".encode()).hexdigest()[:12]


def sample_by_stratum(items: list[dict], key, n_total: int, min_each: int = 15, seed: int = 11) -> list[dict]:
    """Proportional allocation with a per-stratum floor. Adds `weight` = N_h / n_h and `stratum`."""
    rng = random.Random(seed)
    groups: dict = defaultdict(list)
    for d in items:
        groups[key(d)].append(d)
    total = sum(len(v) for v in groups.values())
    alloc = {k: min(len(v), max(min_each, round(n_total * len(v) / total))) for k, v in groups.items()}
    while sum(alloc.values()) > n_total:  # trim the largest strata until we fit
        k = max(alloc, key=lambda x: alloc[x] - min_each if alloc[x] > min_each else -1)
        if alloc[k] <= min_each:
            break
        alloc[k] -= 1
    out = []
    for k, v in groups.items():
        for d in rng.sample(v, alloc[k]):
            out.append({**d, "weight": len(v) / alloc[k], "stratum": str(k)})
    rng.shuffle(out)
    return out
