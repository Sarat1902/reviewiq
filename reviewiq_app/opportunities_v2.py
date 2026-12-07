"""Opportunities v2: hierarchical (business family -> detailed category), built from PRESERVED, VERSIONED Claude labels.

Evidence kinds are kept separate on the page and in the JSON:
  MEASURED      counts taken straight from the data (no AI): totals, recommend rates, products below their class.
  AI-DERIVED    estimates from a class-stratified sample of 1,000 dissatisfied reviews classified by Claude (v2 instructions).
                The ranges here are SAMPLING ranges only. They do NOT include classification error.
  RECOMMENDATION suggested actions. None of them is validated: the v2 instructions have not yet passed the fresh validation.

Usage: python opportunities_v2.py            (reads results/labels/v2/ai_labels_v2_pool1000.json; writes results/opportunities_v2.json)
Nothing here modifies results/opportunities.json (v1), which stays available for comparison.
"""
from __future__ import annotations

import hashlib
import json
import random
import time
from collections import Counter, defaultdict
from pathlib import Path

import core
import opportunities as O
import rootcause_v2 as R

HERE = Path(__file__).parent
V2_LABELS = HERE / "results" / "labels" / "v2" / "ai_labels_v2_pool1000.json"
V1_REGEN_LABELS = HERE / "results" / "labels" / "ai_root_cause_labels.json"
OUT = HERE / "results" / "opportunities_v2.json"
NOCOMP = R.NONE_FAMILY

FAMILY_ACTIONS = {
    "Fit & sizing": "Make fit information explicit first (per-product 'runs small/large' notes, garment measurements, model height). Pattern changes only for styles where the same area or size complaint repeats.",
    "Fabric & materials": "State fabric weight, opacity, feel and care on the listing; check the supplier and wash tests for the styles named in the quotes.",
    "Construction & quality control": "Add inspection checkpoints (seams, zippers, buttons) with the supplier for the styles named in the quotes.",
    "Expectation gap (photos / style)": "Check photos, color accuracy and descriptions against the real product; show drape and fabric close-ups. Pure taste complaints are low priority.",
    "Price & value": "Compare price to the quality customers describe before changing price; the sample is small.",
    "Other": "Read the quotes; shipping, condition and usability issues have owners outside design.",
}
ACTIONS_V2 = dict(O.ACTIONS)
ACTIONS_V2["cut_unflattering"] = ("Narrow category under v2 (shape or proportion is the complaint and size is not blamed). Read the quotes before any redesign; "
                                  "many reviews that look like cut problems are labeled sizing or fit instead.")
ACTIONS_V2["other"] = "Read the quotes; shipping, condition, usability or missing-feature problems have owners outside design."


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _pool_sample(data):
    dis = [d for d in data if d["text"] and (d["rec"] == 0 or d["rating"] <= 2)]
    s1 = core.sample_by_stratum(dis, lambda d: d["cls"], 500, seed=11)
    ids1 = {d["id"] for d in s1}
    s2 = core.sample_by_stratum([d for d in dis if d["id"] not in ids1], lambda d: d["cls"], 500, seed=12)
    return dis, s1 + s2


def _rows(sample, labels: dict, dis):
    rows = []
    for d in sample:
        lb = labels.get(d["id"])
        if lb:
            rows.append({**d, **lb})
    cnt = Counter(d["cls"] for d in rows)
    pop = Counter(d["cls"] for d in dis)
    for d in rows:
        d["weight"] = pop[d["cls"]] / cnt[d["cls"]]
        d["stratum"] = d["cls"]
    return rows


def v2_label_rows(data) -> tuple[list[dict], int]:
    dis, sample = _pool_sample(data)
    lab = {x["review_id"]: x for x in json.loads(V2_LABELS.read_text())}
    rows = _rows(sample, lab, dis)
    for d in rows:
        d["detail"] = d["primary_issue"]
        d["family"] = R.DETAIL_FAMILY[d["detail"]]
    return rows, len(dis)


def v1_regen_rows(data) -> tuple[list[dict], int]:
    dis, sample = _pool_sample(data)
    lab = {x["review_id"]: x for x in json.loads(V1_REGEN_LABELS.read_text())}
    rows = _rows(sample, lab, dis)
    for d in rows:
        d["detail"] = R.NONE if not d["text_supports"] else d["primary_issue"]
        d["family"] = R.DETAIL_FAMILY[d["detail"]]
        d.setdefault("confidence", "n/a")   # v1 instructions had no confidence field
        d.setdefault("evidence", "")
    return rows, len(dis)


class Est:
    def __init__(self, rows, P, seed=5, B=400):
        self.rows, self.P, self.B = rows, P, B
        self.wsum = sum(d["weight"] for d in rows)
        self.rng = random.Random(seed)
        self.strata = defaultdict(list)
        for d in rows:
            self.strata[d["stratum"]].append(d)

    def est(self, pred):
        return sum(d["weight"] for d in self.rows if pred(d)) / self.wsum * self.P

    def sampling_range(self, pred):
        vals = []
        for _ in range(self.B):
            tot = 0.0
            for v in self.strata.values():
                tot += v[0]["weight"] * sum(1 for d in (self.rng.choice(v) for _ in v) if pred(d))
            vals.append(tot / self.wsum * self.P)
        vals.sort()
        return [round(vals[int(.05 * self.B)]), round(vals[int(.95 * self.B)])]


def quotes_for(sub, k=3):
    """Real review text only. Prefer high-confidence, deal-breaker reviews with a verbatim evidence phrase; shorter first."""
    ranked = sorted(sub, key=lambda d: (d["confidence"] != "high", not d["deal_breaker"], len(d["text"])))
    return [{"id": d["id"], "cls": d["cls"], "rating": d["rating"], "text": d["text"][:320], "evidence": d["evidence"],
             "confidence": d["confidence"]} for d in ranked[:k]]


def summarize(rows, P, with_quotes=True):
    e = Est(rows, P)
    fams = []
    for fam in [*R.FAMILIES, NOCOMP]:
        pred_f = lambda d, fam=fam: d["family"] == fam
        sub_f = [d for d in rows if pred_f(d)]
        if not sub_f:
            continue
        details = []
        dlist = R.FAMILIES.get(fam, [R.NONE])
        for det in dlist:
            sub = [d for d in rows if d["detail"] == det]
            if not sub:
                continue
            cls_est = defaultdict(float)
            for d in sub:
                cls_est[d["cls"]] += d["weight"] / e.wsum * P
            phr = Counter((d.get("specific_problem") or "").strip().lower() for d in sub if d.get("specific_problem")).most_common(5)
            item = dict(detail=det, label=R.DETAILS[det]["label"], definition=R.DETAILS[det]["def"],
                        est_reviews=round(e.est(lambda d, det=det: d["detail"] == det)),
                        sampling_range90=e.sampling_range(lambda d, det=det: d["detail"] == det), sample_n=len(sub),
                        low_confidence_share=round(sum(d["confidence"] == "low" for d in sub) / len(sub), 2),
                        deal_breaker_share=round(sum(d["deal_breaker"] for d in sub) / len(sub), 2),
                        top_classes=[dict(cls=c, est_reviews=round(v)) for c, v in sorted(cls_est.items(), key=lambda x: -x[1])[:4]],
                        example_problems=[dict(phrase=p, n=n) for p, n in phr if p],
                        action=ACTIONS_V2.get(det, ""), validated=False)
            if with_quotes:
                item["quotes"] = quotes_for(sub)
            details.append(item)
        details.sort(key=lambda x: -x["est_reviews"])
        cls_est = defaultdict(float)
        for d in sub_f:
            cls_est[d["cls"]] += d["weight"] / e.wsum * P
        fams.append(dict(family=fam, est_reviews=round(e.est(pred_f)), share_of_dissatisfied=round(e.est(pred_f) / P, 3),
                         sampling_range90=e.sampling_range(pred_f), sample_n=len(sub_f),
                         low_confidence_share=round(sum(d["confidence"] == "low" for d in sub_f) / len(sub_f), 2),
                         deal_breaker_share=round(sum(d["deal_breaker"] for d in sub_f) / len(sub_f), 2),
                         top_classes=[dict(cls=c, est_reviews=round(v)) for c, v in sorted(cls_est.items(), key=lambda x: -x[1])[:4]],
                         action=FAMILY_ACTIONS.get(fam, ""), validated=False, details=details,
                         quotes=quotes_for(sub_f, 3) if with_quotes else []))
    fams.sort(key=lambda f: (f["family"] == NOCOMP, -f["est_reviews"]))
    return fams


def _fresh_validation():
    """Headline results of the locked fresh validation, read from the independent recomputation (scripts/final_evaluation.py)."""
    p = HERE / "results" / "final_evaluation" / "summary.json"
    if not p.exists():
        return None
    r = json.loads(p.read_text())
    return dict(n=r["n_scored"], family_agreement=r["family"]["agreement"], family_wilson90=r["family"]["wilson90"], family_kappa=r["family"]["kappa"],
                family_macro_f1=r["family"]["macro_f1"], detail_agreement=r["detail"]["agreement"], detail_kappa=r["detail"]["kappa"],
                criteria_met=r["criteria_overall_pass"], criterion_1_pass=r["family"]["criterion_1_pass"], criterion_2_pass=r["family"]["criterion_2_pass"],
                per_detail={k: dict(human_n=v["human_n"], ai_n=v["ai_n"], precision=v["precision"], recall=v["recall"], low_n=v["low_n"]) for k, v in r["detail"]["per_category"].items()},
                per_family={k: dict(human_n=v["human_n"], ai_n=v["ai_n"], precision=v["precision"], recall=v["recall"], low_n=v["low_n"])
                                                                     for k, v in r["family"]["per_category"].items()},
                confidence_exploratory=dict(high=dict(n=r["confidence_exploratory"]["high"]["n"], family=r["confidence_exploratory"]["high"]["family_agreement"],
                                                      detail=r["confidence_exploratory"]["high"]["detail_agreement"]),
                                            low=dict(n=r["confidence_exploratory"]["low"]["n"], family=r["confidence_exploratory"]["low"]["family_agreement"],
                                                     detail=r["confidence_exploratory"]["low"]["detail_agreement"])))


def v1_page_summary():
    """Numbers shown on the ORIGINAL v1 page (original labeling run; its per-review labels were lost)."""
    d = json.loads((HERE / "results" / "opportunities.json").read_text())["themes"]
    return {"families": {f["family"]: f["est_reviews"] for f in d["families"]},
            "details": {t["issue"]: t["est_reviews"] for t in d["themes"]}, "sample_labeled": d["sample_labeled"]}


def label_agreement(a_rows, b_rows):
    b = {d["id"]: d for d in b_rows}
    n = len(a_rows)
    return dict(n=n, detail_same=round(sum(d["detail"] == b[d["id"]]["detail"] for d in a_rows) / n, 3),
                family_same=round(sum(d["family"] == b[d["id"]]["family"] for d in a_rows) / n, 3))


def main():
    data, _ = core.load_csv_file(HERE / "data" / "reviews.csv")
    rows2, P = v2_label_rows(data)
    rows1, _ = v1_regen_rows(data)
    fams = summarize(rows2, P)
    fams_v1r = summarize(rows1, P, with_quotes=False)
    v1p = v1_page_summary()
    comp = []
    for fam in [*R.FAMILIES, NOCOMP]:
        a = next((f for f in fams if f["family"] == fam), None)
        b = next((f for f in fams_v1r if f["family"] == fam), None)
        comp.append(dict(family=fam, v1_page=v1p["families"].get(fam), v1_regenerated=b["est_reviews"] if b else 0, v2=a["est_reviews"] if a else 0))
    dcomp = []
    for det in [*R.ISSUES_V2, R.NONE]:
        g = lambda fl: next((x["est_reviews"] for f in fl for x in f["details"] if x["detail"] == det), 0)
        dcomp.append(dict(detail=det, v1_page=v1p["details"].get(det), v1_regenerated=g(fams_v1r), v2=g(fams)))
    complaint_rows = [d for d in rows2 if d["detail"] != R.NONE]
    top = [f for f in fams if f["family"] not in (NOCOMP, "Other")][:3]
    priorities = [dict(rank=i + 1, family=f["family"], est_reviews=f["est_reviews"], share_of_dissatisfied=f["share_of_dissatisfied"],
                       sampling_range90=f["sampling_range90"], action=f["action"], low_confidence_share=f["low_confidence_share"],
                       top_details=[dict(detail=d["detail"], est_reviews=d["est_reviews"]) for d in f["details"][:3]], validated=False)
                  for i, f in enumerate(top)]
    v1_strengths = json.loads((HERE / "results" / "opportunities.json").read_text())["strengths"]
    res = dict(
        meta=dict(version="v2", created=time.strftime("%Y-%m-%d %H:%M:%S"), prompt_version=R.PROMPT_VERSION,
                  labels_file=str(V2_LABELS.relative_to(HERE)), labels_sha256=_sha(V2_LABELS),
                  instructions_sha256=_sha(HERE / "results" / "prompts" / "rootcause_v2_instructions.txt"),
                  labeler="Claude Code subagents (sonnet), v2 instructions, star rating not shown to the labeler",
                  population_dissatisfied_with_text=P, sample_labeled=len(rows2)),
        measured=O.measured_section(data),
        estimates=dict(families=fams, population=P, sample_labeled=len(rows2), complaints_in_sample=len(complaint_rows),
                       low_confidence_share=round(sum(d["confidence"] == "low" for d in rows2) / len(rows2), 3)),
        priorities=priorities,
        comparison=dict(families=comp, details=dcomp,
                        label_agreement_v1regen_vs_v2=label_agreement(rows1, rows2),
                        note=("v1_page = numbers on the original v1 page (original labeling run, per-review labels lost); "
                              "v1_regenerated = the same v1 instructions re-run on 2026-12-07; v2 = revised instructions. "
                              "Differences between v1_page and v1_regenerated show run-to-run labeling variation alone.")),
        validation=dict(
            original_baseline=dict(labels="v1 (regenerated 2026-12-07)", n=100, detail_agreement=0.30, kappa=0.2483, macro_f1=0.2847,
                                   family_agreement_post_hoc_exploratory=0.56,
                                   note="Locked human validation of the v1 labels. The family-level figure is a post-hoc exploratory analysis on the same 100 reviews."),
            v2_status=("Validated at the family level on a fresh, pre-registered sample of 100 reviews (single human rater): the frozen criteria were met. "
                       "Detailed categories agreed less often, and recommendations remain unvalidated. See docs/FINAL_EVALUATION.md."),
            fresh_validation=_fresh_validation(),
            criteria=dict(family_agreement_min=0.80, wilson90_lower_min=0.70),
            reader_bias_note="The disagreement analysis that informed the v2 instructions was written by Claude, the same model family as the labeler, and is not ground truth."),
        strengths=dict(carried_over_from_v1=True, validated=False, data=v1_strengths,
                       note="Praise ('protect & promote') was NOT re-labeled or validated in this iteration; these are the v1 aggregates, shown unchanged."),
        limits=["No sales, returns, price or revenue fields exist in the data: nothing here is a dollar estimate.",
                "MEASURED numbers come straight from the data. AI-DERIVED numbers come from Claude classifying a stratified sample of %d dissatisfied reviews." % len(rows2),
                "The ranges are SAMPLING ranges only. They do NOT include classification error: family-level agreement with a human was 87% on the fresh validation and detailed-category agreement 80%, so the labels are not exact.",
                "Labels vary between runs: the same v1 instructions gave only 82% primary-issue agreement between two runs on 50 reviews.",
                "Dissatisfied = marked not-recommended or rated 1-2 stars, with review text. Customers who stayed silent are not observed.",
                "Suggested actions are recommendations, not measured effects, and none is validated."])
    OUT.write_text(json.dumps(res, indent=1))
    print("wrote", OUT)
    for f in fams:
        print(f"{f['family']:36s} est={f['est_reviews']:5d} {f['sampling_range90']} n={f['sample_n']} lowconf={f['low_confidence_share']}")
    for c in comp:
        print(c)
    print(res["comparison"]["label_agreement_v1regen_vs_v2"])


if __name__ == "__main__":
    main()
