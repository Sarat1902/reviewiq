# Final evaluation of ReviewIQ's AI classification

Status: **development frozen.** No prompt, taxonomy or mapping was changed after the fresh sample was drawn
(frozen at commit `0a415ae`; sealed key and Claude's labels committed in `312b1f6`; your locked labels in `7f3afdd`).
All figures below were recomputed independently from `results/validation_fresh/exports/paired_labels.csv`
(`scripts/final_evaluation.py` → `results/final_evaluation/summary.json`) and cross-checked against the app's own export
(`evaluation_summary.csv`); both agree. The evidence is checksummed in `results/validation_fresh/EVIDENCE_SHA256.txt` and enforced by tests.

## 1. Headline result (pre-registered test, fresh sample)
Sample: 100 reviews drawn by simple random sampling (seed 20261208) from the 3,210 dissatisfied reviews outside the development pool, plus 10 repeats that were not scored.
Claude: frozen v2 instructions. Human: one rater, blinded, using the same labeling rules the AI follows.

| Frozen criterion | Result | Outcome |
|---|---|---|
| Family-level agreement ≥ 80% | **87/100 = 87.0%** | **Met** |
| Lower bound of the 90% Wilson interval ≥ 70% | **80.5%** (interval 80.5%–91.6%) | **Met** |
| Both required | | **Criteria met** |

Reported separately (no criterion): detailed-category agreement **80/100 = 80.0%** (90% Wilson 72.7%–85.8%); Cohen's kappa **0.786** (family) and **0.778** (detailed);
macro F1 **0.801** (family) and **0.788** (detailed); lenient detailed agreement (also accepting Claude's secondary issue) **86%**.
Rater consistency on 10 repeated reviews: **10/10** same family and **10/10** same detailed category.

## 2. Per-category performance (your labels = reference)
**Family level** (precision / recall / F1; counts are yours vs Claude's):

| Family | Your n | Claude n | Matches | Precision | Recall | F1 | Note |
|---|---|---|---|---|---|---|---|
| Fit & sizing | 58 | 59 | 54 | 91.5% | 93.1% | **92.3%** | 54 of 58 human-identified complaints correctly classified |
| Fabric & materials | 19 | 16 | 15 | 93.8% | 78.9% | 85.7% | |
| Expectation gap (photos / style) | 14 | 11 | 9 | 81.8% | 64.3% | 72.0% | weakest large family: recall |
| Construction & quality control | 5 | 6 | 5 | 83.3% | 100% | 90.9% | small n |
| No complaint / unclear | 2 | 3 | 2 | 66.7% | 100% | 80.0% | small n |
| Other | 1 | 4 | 1 | 25.0% | 100% | 40.0% | small n; Claude over-uses it |
| Price & value | 1 | 1 | 1 | 100% | 100% | 100% | n = 1, not informative |

**Detailed categories** (selected; full table in `exports/detail_by_category.csv`): `size_runs_large` F1 94.1% (n 17), `size_runs_small` 85.7% (n 10), `length_wrong` 90.9% (n 5),
`construction_defect` 90.9% (n 5), `fabric_thin_sheer` 100% (n 4), `fabric_durability` 85.7% (n 7), `looks_different_than_photo` 80.0% (n 8), `cut_unflattering` 78.6% (n 15).
Weak spots: `fit_body_area` F1 60.9% (precision 58.3%, recall 63.6%), `style_dislike` F1 40.0% (recall 33.3%, n 6), `fabric_feel` recall 62.5%, `other` precision 25% (n 1).
Cells under 10 of your labels are flagged in the exports as low-sample and should be read as directional only.

The 13 family-level disagreements, read as "your family → Claude's family":
Expectation gap → Fit & sizing 3; Fit & sizing → Other 2; Fabric → Fit & sizing 2; one each of Expectation gap → Fabric, Expectation gap → Construction, Fit & sizing → No complaint, Fabric → Other, Fabric → Expectation gap, Fit & sizing → Expectation gap.

## 3. `cut_unflattering`: 8.3% → 84.6% precision
* Original sample (v1 instructions): Claude used it 12 times; you agreed once (precision 1/12 = **8.3%**); you used the label once in total.
* Fresh sample (v2 instructions): Claude used it 13 times; you agreed 11 times (precision **11/13 = 84.6%**, 90% Wilson 62.5%–94.8%; recall 11/15 = 73.3%). You used the label 15 times.
* The fresh interval is wide because there are only 13 uses. The change is large, but see section 5 before crediting the prompt.

## 4. Confidence analysis (EXPLORATORY, post-hoc; not a pre-registered test)
Claude attaches a self-reported `confidence` flag ("high" or "low") to each label. It is an ordinal flag produced by the model, **not a calibrated probability**.

| Claude's flag | Reviews | Family agreement | Detailed agreement |
|---|---|---|---|
| High | 57 | 55/57 = **96.5%** (90% Wilson 89.9%–98.8%) | 52/57 = **91.2%** (83.1%–95.7%) |
| Low | 43 | 32/43 = **74.4%** (62.3%–83.7%) | 28/43 = **65.1%** (52.6%–75.9%) |

* 11 of the 13 family-level disagreements (85%) were on low-confidence labels. Fisher's exact test, family level: p = 0.002; detailed level: p = 0.002. These tests were run after seeing the data and the split was not pre-specified, so treat the p-values as descriptive.
* **Hypothesis (not tested, not implemented):** a human-in-the-loop workflow could accept high-confidence labels automatically (57% of this sample, about 96% family agreement) and send low-confidence labels (43%) to a person. This assumes (a) the flag behaves similarly on new reviews, (b) the humans resolve routed reviews correctly, and (c) 57 reviews is enough to estimate the high-confidence rate. Testing it requires a new, pre-registered sample.
* On the 1,000-review pool Claude flagged 38.2% of its v2 labels as low-confidence, close to the 43% here.

## 5. What this does and does not show (attribution)
The original and fresh evaluations are **not a controlled comparison**, so the improvement from 30% to 80% (detailed) cannot be attributed to the prompt change alone:
1. **Different samples.** The original sample was stratified on Claude's v1 label with a floor per category, which over-represents rare and hard categories; the fresh sample is a simple random sample, so it contains the typical mix, dominated by Fit & sizing (58%).
2. **Different interface.** Original: 14 options in alphabetical order, no rules on screen. Fresh: options grouped by family, a complaint gate, labeling rules and boundary rules shown, an optional second issue.
3. **The human saw the same rules the AI follows.** That raises agreement by construction: it measures agreement between two labelers applying one codebook.
4. **The rater's behavior changed.** You used `cut_unflattering` once originally and 15 times in the fresh set. Part of the precision gain reflects how the label was used, not only how Claude used it.
5. **Rater learning and possible reduction of original noise.** On a second reader's judgment (Claude), 29 original labels contradicted the review text. That reader is the same model family as the labeler and may be biased toward Claude's labels; it is not ground truth. The diagnostic re-label exercise that would have helped separate rater noise from prompt effects has **not** been done.
6. **Different AI labeling run and instructions** (regenerated v1 vs v2). The same v1 instructions gave only 82% agreement between two runs, so some of the change could be run-to-run variation.
7. **One human rater, one sample of 100.** Agreement is with one person, not objective truth. Both the family and detailed figures have intervals of about ±6–7 points. Small families (Price & value, Other, No complaint, Construction) have 1–5 reviews, so their per-family numbers are not reliable.
8. **Scope.** Only dissatisfied reviews with text, only the primary issue, only the root-cause labels. The praise ("protect & promote") labels, the keyword rules and the recommended actions were not validated. The 80% criterion, however, was met at the family level on a pre-registered test.

The consistent story across the evidence: the v1 detailed categories were not reliably separable under the original conditions; family-level agreement is
good under the fresh conditions; the gain cannot be assigned to any single cause. The development-set check (v2 labels vs your original labels: detailed 31%, family 54%) is
consistent with the original labels or interface contributing to the low original agreement, but this is a hypothesis, not an established finding.

## 6. Implications for the Opportunities page (v2)
* Family-level shares are supported by the fresh test (87% agreement; per-family precision and recall shown on each card). Estimates are still sampled (1,000 reviews) and the printed ranges are sampling-only.
* Detailed categories are less reliable (80% overall; weak for `fit_body_area`, `style_dislike`, `fabric_feel`) and are labeled as such.
* Recommended actions remain **unvalidated** suggestions. The praise section was not re-labeled or validated.
* The page's status text was updated from "not yet validated" to the fresh-test result. No estimates, labels, prompts or categories changed.

## 7. Reproduce
```bash
cd reviewiq_app
python scripts/final_evaluation.py          # recomputes everything from exports/paired_labels.csv
python tests/test_all.py && python tests/test_validation.py && python tests/test_evidence_integrity.py && python tests/test_v2_and_sets.py
```
Related: `docs/FRESH_VALIDATION_PROTOCOL.md` (frozen), `docs/VALIDATION_FINDINGS.md` (original 30% baseline), `docs/V2_INSTRUCTIONS_AND_HIERARCHY.md`, `docs/DECISION_LOG.md`, `docs/VERSIONING.md`.
