"""Independent recomputation of the FRESH validation from the exported paired labels (no dependence on validation_sets.py metrics).
READ-ONLY on results/validation_fresh/. Writes results/final_evaluation/summary.json. Does not change prompts or taxonomy.
The confidence split and the original-vs-fresh comparison are EXPLORATORY and post-hoc."""
import collections, csv, json, math, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
import rootcause_v2 as R

ROOT = Path(__file__).parent.parent
FRESH = ROOT / "results" / "validation_fresh"
rows = list(csv.DictReader(open(FRESH / "exports" / "paired_labels.csv")))
main = [r for r in rows if not r["repeat_of"]]
reps = [r for r in rows if r["repeat_of"]]
fam = R.DETAIL_FAMILY
n = len(main)

def wil(k, n_, z=1.645):
    p = k / n_; d = 1 + z * z / n_; c = (p + z * z / (2 * n_)) / d; h = z * math.sqrt(p * (1 - p) / n_ + z * z / (4 * n_ * n_)) / d
    return [round(c - h, 3), round(c + h, 3)]

def kappa(pairs):
    N = len(pairs); po = sum(h == a for h, a in pairs) / N
    hc = collections.Counter(h for h, _ in pairs); ac = collections.Counter(a for _, a in pairs)
    return (po - sum(hc[c] * ac[c] for c in hc) / N / N) / (1 - sum(hc[c] * ac[c] for c in hc) / N / N)

def fisher(a, b, c, d):
    N = a + b + c + d; r1 = a + b; c1 = a + c
    pm = lambda x: math.comb(r1, x) * math.comb(N - r1, c1 - x) / math.comb(N, c1)
    p0 = pm(a)
    return sum(pm(x) for x in range(max(0, c1 - (N - r1)), min(r1, c1) + 1) if pm(x) <= p0 + 1e-12)

def percat(pairs):
    out = {}
    for c in sorted({x for p in pairs for x in p}):
        tp = sum(h == c and a == c for h, a in pairs); hn = sum(h == c for h, _ in pairs); an = sum(a == c for _, a in pairs)
        p = tp / an if an else None; r = tp / hn if hn else None
        f = 2 * p * r / (p + r) if p and r else (0.0 if p is not None and r is not None else None)
        out[c] = dict(human_n=hn, ai_n=an, matches=tp, precision=p and round(p, 4), recall=r and round(r, 4), f1=f and round(f, 4),
                      precision_ci90=wil(tp, an) if an else None, recall_ci90=wil(tp, hn) if hn else None, low_n=hn < 10)
    return out

fp = [(fam[r["human_detail"]], fam[r["ai_detail"]]) for r in main]
dp = [(r["human_detail"], r["ai_detail"]) for r in main]
fa, da = sum(h == a for h, a in fp), sum(h == a for h, a in dp)
fpc, dpc = percat(fp), percat(dp)
mf = lambda pc: round(sum(v["f1"] for v in pc.values() if v["human_n"] > 0 and v["f1"] is not None) / sum(1 for v in pc.values() if v["human_n"] > 0 and v["f1"] is not None), 4)
crit = json.loads((FRESH / "criteria.json").read_text())
conf = {}
for c in ("high", "low"):
    s = [r for r in main if r["ai_confidence"] == c]
    f_ok = sum(fam[r["human_detail"]] == fam[r["ai_detail"]] for r in s); d_ok = sum(r["human_detail"] == r["ai_detail"] for r in s)
    conf[c] = dict(n=len(s), family_agree=f_ok, family_agreement=round(f_ok / len(s), 4), family_ci90=wil(f_ok, len(s)),
                   detail_agree=d_ok, detail_agreement=round(d_ok / len(s), 4), detail_ci90=wil(d_ok, len(s)))
h, l = conf["high"], conf["low"]
fam_dis = [r for r in main if fam[r["human_detail"]] != fam[r["ai_detail"]]]
first = {r["review_id"]: r for r in main}
res = {
    "note": "Recomputed independently from exports/paired_labels.csv. Confidence and original-vs-fresh sections are EXPLORATORY.",
    "n_scored": n, "n_repeats": len(reps),
    "criteria_frozen": crit,
    "family": dict(agreement=round(fa / n, 4), matches=fa, wilson90=wil(fa, n), kappa=round(kappa(fp), 4), macro_f1=mf(fpc), per_category=fpc,
                   criterion_1_pass=fa / n >= crit["family_agreement_min"], criterion_2_pass=wil(fa, n)[0] >= crit["family_wilson90_lower_min"]),
    "detail": dict(agreement=round(da / n, 4), matches=da, wilson90=wil(da, n), kappa=round(kappa(dp), 4), macro_f1=mf(dpc), per_category=dpc),
    "criteria_overall_pass": fa / n >= crit["family_agreement_min"] and wil(fa, n)[0] >= crit["family_wilson90_lower_min"],
    "confidence_exploratory": dict(high=h, low=l, fisher_exact_p_family=round(fisher(h["family_agree"], h["n"] - h["family_agree"], l["family_agree"], l["n"] - l["family_agree"]), 4),
        fisher_exact_p_detail=round(fisher(h["detail_agree"], h["n"] - h["detail_agree"], l["detail_agree"], l["n"] - l["detail_agree"]), 4),
        family_disagreements_by_confidence=dict(collections.Counter(r["ai_confidence"] for r in fam_dis)),
        hypothetical_routing=dict(low_confidence_to_human_share=round(l["n"] / n, 3), automated_share=round(h["n"] / n, 3),
            automated_family_agreement=h["family_agreement"],
            note="Hypothesis for a future test only: assumes humans resolve routed reviews correctly. Self-reported confidence is an ordinal flag, not a calibrated probability.")),
    "family_disagreement_pairs": collections.Counter(f"{fam[r['human_detail']]} -> {fam[r['ai_detail']]}" for r in fam_dis).most_common(),
    "intra_rater": dict(n=len(reps), family_same=sum(fam[first[r["repeat_of"]]["human_detail"]] == fam[r["human_detail"]] for r in reps),
                        detail_same=sum(first[r["repeat_of"]]["human_detail"] == r["human_detail"] for r in reps)),
    "original_vs_fresh_exploratory": dict(
        original=dict(n=100, detail_agreement=0.30, kappa=0.2483, macro_f1=0.2847, cut_unflattering_precision=0.0833, cut_ai_n=12, cut_human_used=1),
        fresh=dict(n=n, detail_agreement=round(da / n, 4), kappa=round(kappa(dp), 4), macro_f1=mf(dpc), cut_unflattering_precision=dpc["cut_unflattering"]["precision"],
                   cut_ai_n=dpc["cut_unflattering"]["ai_n"], cut_human_used=dpc["cut_unflattering"]["human_n"]),
        not_a_controlled_comparison=["different samples (original: stratified on Claude's v1 label with a floor per category, oversampling rare categories; fresh: simple random sample)",
            "different labeling interface (original: 14 options alphabetical, no rules on screen; fresh: options grouped by family, complaint gate, rules and boundary rules shown, optional second issue)",
            "the human saw the same rules the AI follows, which raises agreement by construction",
            "the human used cut_unflattering once originally and %d times in the fresh sample, so the rater's use of the category changed" % dpc["cut_unflattering"]["human_n"],
            "rater learning and possible reduction of the original noise (29 original labels contradicted the text on a second reader's judgment)",
            "different AI labeling run and instructions (v1 regenerated vs v2)"]),
}
(ROOT / "results" / "final_evaluation" / "summary.json").write_text(json.dumps(res, indent=1))
print(json.dumps({k: res[k] for k in ("n_scored", "criteria_overall_pass")}), "family", res["family"]["agreement"], res["family"]["wilson90"], "detail", res["detail"]["agreement"])
print("fit&sizing", {k: fpc["Fit & sizing"][k] for k in ("human_n", "ai_n", "matches", "precision", "recall", "f1")})
print("cut", {k: dpc["cut_unflattering"][k] for k in ("human_n", "ai_n", "matches", "precision", "precision_ci90", "recall")})
print("conf", h["n"], h["family_agreement"], h["detail_agreement"], "|", l["n"], l["family_agreement"], l["detail_agreement"], "| fisher", res["confidence_exploratory"]["fisher_exact_p_family"])
print(res["confidence_exploratory"]["family_disagreements_by_confidence"], res["family_disagreement_pairs"], res["intra_rater"])
for c, v in fpc.items(): print(f"  {c:34s} n_h={v['human_n']:3d} n_ai={v['ai_n']:3d} P={v['precision']} R={v['recall']} F1={v['f1']} {'LOW-N' if v['low_n'] else ''}")
