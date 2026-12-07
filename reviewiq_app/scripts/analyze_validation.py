"""POST-HOC EXPLORATORY analysis of the locked human validation (100 reviews). READ-ONLY on results/validation/.
Writes only to results/validation_analysis/. Nothing here changes the original labels or exports, and nothing here is a
generalizable accuracy estimate: the mappings below were fixed in this file BEFORE the broad-category numbers were computed,
but they were chosen after the 100 reviews and their disagreements had been seen.
Usage: python scripts/analyze_validation.py"""
import csv, json, math, sys
from collections import Counter
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
import validation as V

SRC, OUT = V.VAL_DIR, V.HERE / "results" / "validation_analysis"
assert OUT != SRC

# Mapping A = the families the Opportunities page ALREADY uses (opportunities.py), so it was not invented for this analysis.
MAP_PAGE = {"size_runs_small": "Fit & sizing", "size_runs_large": "Fit & sizing", "length_wrong": "Fit & sizing",
            "fit_body_area": "Fit & sizing", "cut_unflattering": "Fit & sizing",
            "fabric_thin_sheer": "Fabric & materials", "fabric_feel": "Fabric & materials", "fabric_durability": "Fabric & materials",
            "looks_different_than_photo": "Expectation gap (photos / style)", "style_dislike": "Expectation gap (photos / style)",
            "construction_defect": "Construction & QC", "price_value": "Price & value", "other": "Other / none", "none_unclear": "Other / none"}
# Mapping B = proposed hierarchy: cut/style separated from measurable size & fit, because they need different business actions.
MAP_PROPOSED = {"size_runs_small": "Size & fit", "size_runs_large": "Size & fit", "length_wrong": "Size & fit", "fit_body_area": "Size & fit",
                "cut_unflattering": "Shape & style", "style_dislike": "Shape & style",
                "fabric_thin_sheer": "Fabric", "fabric_feel": "Fabric", "fabric_durability": "Fabric",
                "construction_defect": "Construction / QC", "looks_different_than_photo": "Photo & description gap",
                "price_value": "Price & value", "other": "Other / none", "none_unclear": "Other / none"}

def wilson(k, n, z=1.645):
    if n == 0: return None
    p = k / n; d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d; h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(c - h, 3), round(c + h, 3)]

def broad(pairs, mp):
    bp = [(mp[r["human"]], mp[r["ai_category"]]) for r in pairs]
    n = len(bp); agree = sum(h == a for h, a in bp) / n
    cats = sorted({c for p in bp for c in p})
    cm = {h: {a: 0 for a in cats} for h in cats}
    for h, a in bp: cm[h][a] += 1
    hc, ac = Counter(h for h, _ in bp), Counter(a for _, a in bp)
    per = []
    for c in cats:
        tp = cm[c][c]; p = tp / ac[c] if ac[c] else None; r = tp / hc[c] if hc[c] else None
        per.append({"group": c, "human_n": hc[c], "ai_n": ac[c], "matches": tp, "precision": p and round(p, 3), "recall": r and round(r, 3)})
    return {"agreement": round(agree, 4), "kappa": round(V.kappa(bp), 4), "per_group": per, "confusion": cm,
            "agreement_ci90_wilson": wilson(sum(h == a for h, a in bp), n)}

st = V.Store(SRC)
pairs = st.pairs()                                   # raises unless locked
rep = st.report()
key = {k["id"]: k for k in json.loads(st.key_f.read_text())["items"]}
rev = {int(r["review_id"]): r for r in csv.DictReader(open(OUT / "disagreement_review.csv"))}
dis_ids = {p["id"] for p in pairs if p["human"] != p["ai_category"]}
assert set(rev) == dis_ids and len(dis_ids) == 70

res = {"note": "POST-HOC EXPLORATORY. Same 100 reviews that produced the original result. Not a generalizable accuracy estimate.",
       "originals_reproduced": {k: rep[k] for k in ("n", "agreement", "agreement_weighted", "agreement_lenient_secondary", "kappa", "macro_f1", "n_disagreements")}}

# 1. reader classification of the 70 disagreements (reader = Claude; NOT a third human rater, same model family as the labeler)
res["disagreement_types"] = dict(Counter(r["reader_classification"] for r in rev.values()))
res["size_direction_reversals"] = sum(int(r["size_direction_reversed"]) for r in rev.values())
n_h = res["disagreement_types"].get("human_label_contradicts_text", 0)
n_nc = res["disagreement_types"].get("positive_review_no_complaint", 0)
# sensitivity ceiling, NOT a result: counts every flagged case as if it resolved fully in the AI's favour
res["sensitivity_ceiling_not_a_result"] = {"if_all_human_contradicts_text_and_positive_reviews_counted_as_agreement": round((30 + n_h + n_nc) / 100, 2),
    "meaning": "even under this maximal assumption agreement stays below 80%, so definition overlap and primary-issue choice also matter"}

# 2. label usage
hc, ac = Counter(p["human"] for p in pairs), Counter(p["ai_category"] for p in pairs)
res["label_usage"] = {c: {"human": hc[c], "ai": ac[c]} for c in V.CATEGORIES}

# 3. cut_unflattering investigation
cut = [p for p in pairs if p["ai_category"] == "cut_unflattering"]
res["cut_unflattering"] = {
    "ai_n": len(cut), "human_agrees": sum(p["human"] == "cut_unflattering" for p in cut), "human_used_label_total": hc["cut_unflattering"],
    "human_labels_for_ai_cut": dict(Counter(p["human"] for p in cut)),
    "reader_types_for_ai_cut_disagreements": dict(Counter(rev[p["id"]]["reader_classification"] for p in cut if p["id"] in rev)),
    "ai_secondary_for_ai_cut": dict(Counter(p["ai_secondary"] or "none" for p in cut)),
    "human_fit_and_sizing_family_share": [sum(MAP_PAGE[p["human"]] == "Fit & sizing" for p in cut), len(cut)],
    "human_fit_and_sizing_family_share_ci90": wilson(sum(MAP_PAGE[p["human"]] == "Fit & sizing" for p in cut), len(cut)),
    "pool_share_ai_cut": round(key and json.loads(st.key_f.read_text())["meta"]["pool_by_category"]["cut_unflattering"] / 1000, 3)}
res["human_label_for_cut_like_reviews"] = {"human_cut_unflattering_total": hc["cut_unflattering"]}

# 4. broader-category agreement (post-hoc)
res["broad_mapping_page_families"] = {"mapping": MAP_PAGE, **broad(pairs, MAP_PAGE)}
res["broad_mapping_proposed"] = {"mapping": MAP_PROPOSED, **broad(pairs, MAP_PROPOSED)}
# same, excluding the apparent-human-error and positive-review rows (reader judgment; shown only to size the effect)
clean = [p for p in pairs if not (p["id"] in rev and rev[p["id"]]["reader_classification"] in ("human_label_contradicts_text", "positive_review_no_complaint"))]
res["fine_agreement_excluding_flagged_rows"] = {"n": len(clean), "agreement": round(sum(p["human"] == p["ai_category"] for p in clean) / len(clean), 4),
    "note": "reader-flagged rows removed; reader is the same model family as the labeler, so treat as illustrative"}
res["broad_page_excluding_flagged_rows"] = broad(clean, MAP_PAGE)["agreement"]
OUT.mkdir(exist_ok=True)
(OUT / "analysis.json").write_text(json.dumps(res, indent=1))
for nm, mp in (("broad_page_families", MAP_PAGE), ("broad_proposed", MAP_PROPOSED)):
    b = res["broad_mapping_page_families" if nm == "broad_page_families" else "broad_mapping_proposed"]
    cats = sorted(b["confusion"])
    with open(OUT / f"{nm}_confusion.csv", "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n"); w.writerow(["human \\ ai"] + cats)
        for h in cats: w.writerow([h] + [b["confusion"][h][a] for a in cats])
print(json.dumps({k: v for k, v in res.items() if k not in ("broad_mapping_page_families", "broad_mapping_proposed", "label_usage")}, indent=1))
for k in ("broad_mapping_page_families", "broad_mapping_proposed"):
    print(k, res[k]["agreement"], res[k]["kappa"], res[k]["agreement_ci90_wilson"]); [print("  ", p) for p in res[k]["per_group"]]
print({c: v for c, v in res["label_usage"].items()})
