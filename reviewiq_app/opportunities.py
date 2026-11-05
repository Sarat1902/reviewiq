"""Build the "Opportunities" analysis: where is dissatisfaction concentrated, what is it about, and what lever fixes it.

Two evidence sources, kept separate:
  A. MEASURED on all reviews (no AI, no keywords): class/product-level recommendation and rating gaps.
  B. ESTIMATED from a class-stratified sample of dissatisfied reviews labeled by Claude agents (root causes).
No sales, returns, price or revenue data exists in the file, so nothing here is a dollar figure.
Usage: python opportunities.py <labels_dir> <labeler description>
"""
from __future__ import annotations

import json
import math
import random
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import core
import rootcause

FAMILIES = {
    "Fit & sizing": ["size_runs_small", "size_runs_large", "length_wrong", "fit_body_area", "cut_unflattering"],
    "Fabric & materials": ["fabric_thin_sheer", "fabric_feel", "fabric_durability"],
    "Construction & quality control": ["construction_defect"],
    "Expectation gap (photos / style)": ["looks_different_than_photo", "style_dislike"],
    "Price & value": ["price_value"],
    "Other": ["other"],
}
ISSUE_FAMILY = {i: f for f, v in FAMILIES.items() for i in v}

ACTIONS = {
    "size_runs_small": "Add a per-product fit note (\"runs small - size up\") and a size chart with real garment measurements. If it recurs on the same styles, regrade the pattern.",
    "size_runs_large": "Add a per-product fit note (\"runs large - size down\") and garment measurements. If it recurs on the same styles, regrade the pattern.",
    "length_wrong": "State length on the listing (hem/sleeve/inseam in inches) and show the model's height; review length specs for the worst styles.",
    "fit_body_area": "Review the pattern at the problem area (bust, arms, hips, neckline) for the worst-offending styles; add fit notes for that area.",
    "cut_unflattering": "Treat as a design review: pull the lowest-rated styles with this complaint and rework or retire the cut; show fit on more body types.",
    "fabric_thin_sheer": "Specify fabric weight/opacity on the listing; add lining or thicker fabric to the styles named in the evidence.",
    "fabric_feel": "Describe fabric feel on the listing (itchy/stiff/stretch); switch the trim or fabric on the worst styles.",
    "fabric_durability": "Audit fabric supplier and wash-testing for the affected styles; add care instructions.",
    "construction_defect": "Add inspection checkpoints (seams, zippers, buttons) with the supplier for the affected styles; track defect reports per Clothing ID.",
    "looks_different_than_photo": "Re-shoot or color-correct photos; add a swatch/true-color note and fabric close-ups.",
    "style_dislike": "Mostly taste. Low priority unless concentrated in specific styles; consider better photos showing how it drapes.",
    "price_value": "Compare price to the fabric/quality customers describe; test price or upgrade materials on the affected styles.",
    "other": "Read the examples; no clear action from the labeled sample.",
}
QUICK_WIN = {"sizing_info", "photos_description"}


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (c - h, c + h)


def measured_section(data: list[dict]) -> dict:
    N = len(data)
    notrec = sum(1 for d in data if d["rec"] == 0)
    base = 1 - notrec / N
    out = dict(total_reviews=N, not_recommended=notrec, recommend_rate=round(base, 4),
               avg_rating=round(sum(d["rating"] for d in data) / N, 3))
    by_cls = defaultdict(list)
    for d in data:
        by_cls[d["cls"]].append(d)
    cls_rows = []
    for c, v in by_cls.items():
        k = sum(1 for d in v if d["rec"] == 0)
        cls_rows.append(dict(cls=c, n=len(v), recommend_rate=round(1 - k / len(v), 4), avg_rating=round(sum(d["rating"] for d in v) / len(v), 3),
                             not_recommended=k, excess_not_recommended=round(k - (1 - base) * len(v), 1)))
    out["classes"] = sorted([r for r in cls_rows if r["n"] >= 30], key=lambda r: -r["excess_not_recommended"])
    # products reliably worse than their own class average
    cls_rate = {r["cls"]: 1 - r["not_recommended"] / r["n"] for r in cls_rows}
    by_item = defaultdict(list)
    for d in data:
        if d["item"]:
            by_item[d["item"]].append(d)
    prod = []
    for it, v in by_item.items():
        if len(v) < 25:
            continue
        cls = Counter(d["cls"] for d in v).most_common(1)[0][0]
        k = sum(1 for d in v if d["rec"] == 0)
        lo, hi = wilson(len(v) - k, len(v))  # interval for recommend rate
        expected = (1 - cls_rate[cls]) * len(v)
        prod.append(dict(item=it, cls=cls, dept=v[0]["dept"], n=len(v), recommend_rate=round(1 - k / len(v), 3),
                         class_recommend_rate=round(cls_rate[cls], 3), avg_rating=round(sum(d["rating"] for d in v) / len(v), 2),
                         not_recommended=k, excess_not_recommended=round(k - expected, 1),
                         reliably_below_class=hi < cls_rate[cls]))
    prod.sort(key=lambda r: -r["excess_not_recommended"])
    out["products_evaluated"] = len(prod)
    out["worst_products"] = [p for p in prod if p["reliably_below_class"]][:15]
    top = out["worst_products"][:10]
    out["top10_products_share"] = dict(
        reviews=sum(p["n"] for p in top), share_of_all_reviews=round(sum(p["n"] for p in top) / N, 4),
        not_recommended=sum(p["not_recommended"] for p in top), share_of_all_not_recommended=round(sum(p["not_recommended"] for p in top) / notrec, 4))
    return out


def theme_section(data: list[dict], labels_dir: Path, who: str, seed: int = 5) -> dict:
    dis_all = [d for d in data if d["text"] and (d["rec"] == 0 or d["rating"] <= 2)]
    sample = core.sample_by_stratum(dis_all, lambda d: d["cls"], 500)
    lab = {}
    for f in sorted(labels_dir.glob("chunk_*.json")):
        for r in json.loads(f.read_text()):
            lab[r["review_id"]] = r
    rows = []
    for d in sample:
        r = lab.get(d["id"])
        if r and r.get("primary_issue") in rootcause.ISSUES and r.get("lever") in rootcause.LEVERS:
            rows.append({**d, **r})
    P = len(dis_all)
    wsum = sum(d["weight"] for d in rows)

    def est(pred):
        return sum(d["weight"] for d in rows if pred(d)) / wsum * P

    rng = random.Random(seed)
    strata = defaultdict(list)
    for d in rows:
        strata[d["stratum"]].append(d)

    def boot(pred, B=400):
        vals = []
        for _ in range(B):
            tot = 0.0
            for v in strata.values():
                w = v[0]["weight"]
                tot += w * sum(1 for d in (rng.choice(v) for _ in v) if pred(d))
            vals.append(tot / wsum * P)
        vals.sort()
        return round(vals[int(.05 * B)]), round(vals[int(.95 * B)])

    supports = [d for d in rows if d["text_supports"]]
    issue_counts = Counter(d["primary_issue"] for d in supports)
    themes = []
    for iss in rootcause.ISSUES:
        pred = lambda d, iss=iss: d["text_supports"] and d["primary_issue"] == iss
        sub = [d for d in rows if pred(d)]
        if not sub:
            continue
        lo, hi = boot(pred)
        phr = Counter(d["specific_problem"].strip().lower() for d in sub).most_common(6)
        cls_est = defaultdict(float)
        for d in sub:
            cls_est[d["cls"]] += d["weight"] / wsum * P
        quotes = sorted(sub, key=lambda d: (-int(d["deal_breaker"]), len(d["text"])))
        quotes = [dict(id=d["id"], cls=d["cls"], rating=d["rating"], text=d["text"][:320]) for d in quotes[:3]]
        levers = Counter(d["lever"] for d in sub).most_common(2)
        themes.append(dict(
            issue=iss, family=ISSUE_FAMILY[iss], description=rootcause.ISSUES[iss],
            est_reviews=round(est(pred)), ci90=[lo, hi], share_of_dissatisfied=round(est(pred) / P, 3), sample_n=len(sub),
            deal_breaker_share=round(sum(1 for d in sub if d["deal_breaker"]) / len(sub), 2),
            main_lever=levers[0][0], quick_win=levers[0][0] in QUICK_WIN, levers=[dict(lever=l, n=n) for l, n in levers],
            top_classes=[dict(cls=c, est_reviews=round(v)) for c, v in sorted(cls_est.items(), key=lambda x: -x[1])[:4]],
            example_problems=[dict(phrase=p, n=n) for p, n in phr], quotes=quotes, action=ACTIONS[iss]))
    themes.sort(key=lambda t: -t["est_reviews"])
    fam = []
    for f, iss_list in FAMILIES.items():
        pred = lambda d, s=set(iss_list): d["text_supports"] and d["primary_issue"] in s
        n = sum(1 for d in rows if pred(d))
        if n:
            lo, hi = boot(pred)
            fam.append(dict(family=f, est_reviews=round(est(pred)), ci90=[lo, hi], share_of_dissatisfied=round(est(pred) / P, 3), sample_n=n,
                            issues=iss_list))
    fam.sort(key=lambda t: -t["est_reviews"])
    lever_tot = Counter()
    for d in supports:
        lever_tot[d["lever"]] += d["weight"] / wsum * P
    return dict(
        population_dissatisfied_with_text=P, sample_labeled=len(rows), labeler=who,
        text_supports_share=round(len(supports) / len(rows), 3) if rows else None,
        families=fam, themes=themes,
        levers=[dict(lever=l, description=rootcause.LEVERS[l], est_reviews=round(v)) for l, v in lever_tot.most_common()],
        theme_by_class=_theme_class(rows, wsum, P))


def _theme_class(rows, wsum, P):
    cells = defaultdict(lambda: [0, 0.0])
    for d in rows:
        if d["text_supports"]:
            c = cells[(d["cls"], ISSUE_FAMILY[d["primary_issue"]])]
            c[0] += 1
            c[1] += d["weight"] / wsum * P
    return [dict(cls=k[0], family=k[1], sample_n=v[0], est_reviews=round(v[1])) for k, v in sorted(cells.items(), key=lambda x: -x[1][1]) if v[0] >= 4][:30]


def priorities(measured: dict, th: dict) -> list[dict]:
    """First few things to target: biggest estimated reach, fixable lever, concrete evidence."""
    out = []
    P = th["population_dissatisfied_with_text"]
    cand = [t for t in th["themes"] if t["issue"] not in ("other", "style_dislike") and t["main_lever"] != "none"]
    for t in cand[:5]:
        wp = [p for p in measured["worst_products"]]
        out.append(dict(
            title=t["issue"].replace("_", " ").capitalize(), issue=t["issue"], family=t["family"],
            est_reviews=t["est_reviews"], ci90=t["ci90"], share_of_dissatisfied=t["share_of_dissatisfied"],
            where=t["top_classes"], lever=t["main_lever"], quick_win=t["quick_win"], action=t["action"],
            specifics=t["example_problems"][:4], quotes=t["quotes"][:2], sample_n=t["sample_n"],
            confidence="medium" if t["sample_n"] >= 25 else "low (small sample)", deal_breaker_share=t["deal_breaker_share"]))
    return out


def main():
    labels_dir, who = Path(sys.argv[1]), sys.argv[2]
    data, _ = core.load_csv_file(core.HERE / "data" / "reviews.csv")
    m = measured_section(data)
    t = theme_section(data, labels_dir, who)
    res = dict(measured=m, themes=t, priorities=priorities(m, t),
               meta=dict(created=time.strftime("%Y-%m-%d %H:%M:%S"),
                         limits=["No sales, returns, price or revenue fields exist in the data: nothing here is a dollar estimate.",
                                 "Theme counts are estimates from a class-stratified sample of dissatisfied reviews (n=%d); see 90%% intervals." % t["sample_labeled"],
                                 "Dissatisfied = marked not-recommended or rated 1-2 stars, with review text. Customers who stayed silent are not observed.",
                                 "Root causes were labeled by Claude agents, not humans; verify by reading the example quotes.",
                                 "Suggested actions are recommendations, not measured effects."]))
    out = core.HERE / "results" / "opportunities.json"
    out.write_text(json.dumps(res, indent=1))
    print("wrote", out, "| themes", len(t["themes"]), "| priorities", len(res["priorities"]))


if __name__ == "__main__":
    main()
