# Validation findings (original result, post-hoc analysis, implications)

**Status:** everything below the "Original result" section is a **post-hoc exploratory analysis** of the same 100 reviews
that produced the original result. It explains the result and generates hypotheses. It is **not** an improved or
generalizable accuracy estimate. Original evidence is preserved unchanged in `results/validation/` (SHA-256 manifest:
`results/validation_analysis/EVIDENCE_SHA256.txt`, enforced by `tests/test_evidence_integrity.py`).

## 1. Original result (locked 2026-12-07 19:39:55; reproduced exactly from the raw labels)
| Metric | Value |
|---|---|
| Overall agreement | 30% (90% bootstrap range 22–38%) |
| Pool-weighted agreement | 27.4% |
| Lenient agreement (also accepts Claude's secondary issue) | 37% |
| Cohen's kappa | 0.25 (fair; range 0.17–0.32) |
| Macro F1 | 0.28 |
| Disagreements | 70 of 100 |

The target of 80% was **not** met. This is a real negative result for the issue-level labels.

## 2. What the 70 disagreements look like
I read every disagreement (review text, both labels, Claude's secondary issue and note, your notes) and classified each in
`results/validation_analysis/disagreement_review.csv`. **Caveat that matters:** the reader is Claude, the same model family
that produced the labels, so the reading may be biased toward Claude's labels. These are a second reader's judgments,
**not** ground truth and not a third human rater. Neither side was assumed correct.

| Type | n | Meaning |
|---|---|---|
| Your label contradicts explicit text | 29 | e.g. text says "runs two sizes too small", label is `size_runs_large`; pilling labeled `fabric_thin_sheer`; "good length" labeled `length_wrong` |
| Overlapping category definitions | 23 | both labels defensible (boxy = size or cut? "doesn't look like the photo" = photo gap or dislike?) |
| Different primary issue | 13 | review states 2–3 real issues; each side picked another (in 6 your label equals Claude's secondary issue) |
| Positive review, no complaint | 4 | text is positive; you labeled the topic; `none_unclear` was never used (0 of 100) |
| Ambiguous text | 1 | too vague to call |
| Claude clearly wrong | 0 | I found none, which I treat with suspicion given the same-model-family caveat |

Specific patterns:
* **Size direction reversals: 6** (`size_runs_small` ↔ `size_runs_large` where the text states the opposite direction).
  I cannot tell from the data whether this is a misreading of the label names, misclicks, or fatigue.
  The UI listed options alphabetically, with "size runs large" and "size runs small" adjacent.
* **Unused labels:** you used `cut_unflattering` once and `looks_different_than_photo` once, Claude 12 and 8 times;
  you used `style_dislike` 15 times, Claude 6; you never used `none_unclear`, Claude 5 times.
  So the three "appearance/expectation" labels (`cut_unflattering`, `style_dislike`, `looks_different_than_photo`) are read very differently by the two labelers: 28 of the 70 disagreements involve at least one of them, but only 5 are confusions *among* the three. Merging the three would not fix most of the gap; much of it is appearance labels vs size/fit/fabric labels.
* **Sensitivity ceiling (not a result):** if all 29 contradicts-text cases and 4 positive-review cases were counted as agreements, agreement would be 63%. Even then it stays below 80%, so definition overlap and primary-issue choice matter, not only rater error.
* Rows the reader flagged as human-contradicts-text or positive were removed in one illustrative calculation: fine-grained agreement on the remaining 67 rows is 44.8%. This is illustrative only.

**The apparent label noise on your side is itself a finding.** A single rater with 29 text-contradicting labels means the
human reference is not clean ground truth. Before treating 30% as Claude's accuracy, the reference should be checked
(Section 7, test-retest and a second rater).

## 3. Why `cut_unflattering` has 8.3% precision
Claude assigned `cut_unflattering` to 12 of the 100 reviews; you agreed on 1 (and used the label once in total).
Of the 11 disagreements: **8 overlapping definitions, 2 your label contradicts text, 1 different primary choice**.
What you assigned instead: `size_runs_large` 3, `construction_defect` 2, `style_dislike` 2, `fit_body_area` 1, `size_runs_small` 1, `fabric_feel` 1, `other` 1.

Findings:
1. **The definition overlaps three other labels.** "Cut, shape or proportions look bad … even if the size is right" collides with `size_runs_large` (boxy, oversized, baggy), `fit_body_area` (bust/waist) and `style_dislike` ("doesn't look good"). Claude's own secondary issue for these 12 was `fit_body_area` ×4, `fabric_feel` ×3, `looks_different_than_photo` ×2, `style_dislike` ×1.
2. **The "even if the size is right" condition is rarely checkable.** Most reviews that call a garment boxy or flour-sack-like also imply it is too big; the text does not say the size was right.
3. **It is the largest AI category** (22% of the 1,000-review pool) and was already known to behave like a catch-all: the earlier prompt-v2 experiment did not shrink it (10 → 11 labels of 50).
4. **Only 6 of the 12 (50%; 90% range 29–71%) land in the "Fit & sizing" family under your labels.** The rest scatter to style, construction, fabric and other.
5. Small sample (12): the precision of 8.3% is imprecise, but 1 of 12 is hard to explain by chance alone with a label that is meant to be a distinct category.

Conclusion: the low precision is mostly a **definition and boundary problem** (plus some rater noise), not evidence that
Claude misread those reviews. It is, however, strong evidence that "cut_unflattering" as currently defined is **not a
reliably separable category**, which weakens its #1 rank on the Opportunities page.

## 4. Broader-category agreement (post-hoc, exploratory)
Two mappings, fixed in `scripts/analyze_validation.py` before the numbers were computed, but chosen after seeing the
disagreements. Both are reported, including the one that scored lower.

| Mapping | Groups | Agreement | Kappa |
|---|---|---|---|
| A. Families already used by the Opportunities page | Fit & sizing; Fabric & materials; Expectation gap (photo/style); Construction & QC; Price & value; Other/none | **56%** (90% range 48–64%) | 0.41 |
| B. Proposed hierarchy (cut/style split from measurable size & fit) | Size & fit; Shape & style; Fabric; Construction/QC; Photo & description gap; Price & value; Other/none | **50%** (42–58%) | 0.37 |

By group under mapping A (precision / recall; your n vs Claude n): Fit & sizing 65% / 70% (40 vs 43); Fabric 62% / 65% (20 vs 21);
Expectation gap 50% / 44% (16 vs 14); Construction 29% / 29% (7 vs 7); Price & value 100% / 50% (10 vs 5); Other/none 10% / 14%.
Broad grouping helps (30% → 56%) but remains well below 80%. Fit & sizing is the most reliable group. Construction and Other/none are not reliable. The sample is stratified on Claude's issue label, so these are not population rates.

## 5. Implications for the Opportunities page
| Claim | Status |
|---|---|
| Measured facts (counts, recommend rates, class sizes) | **Unaffected**: they come from the data, not from labels. |
| Issue ranking (e.g. "#1 cut_unflattering, ~1,078 reviews") | **Not supported.** 30% issue-level agreement; the top issue has 8.3% precision and was used once by the human labeler. |
| Family level (Fit & sizing ≈ 59% of dissatisfied reviews) | **Directionally plausible, not confirmed.** Fit & sizing has the best agreement (about 65–70%) but is still imperfect; cut_unflattering reviews fall 50% into it. |
| Lever and action per issue (e.g. cut → product design; size → sizing info) | **Not validated.** Many "cut" reviews read as `size_runs_large` by the human, whose lever is sizing information, not redesign. |
| The 90% ranges on the page | **Misleading as stated.** They reflect sampling only, not labeling error, and the run-to-run label stability was 82% (41/50). |
| Praise ("protect & promote") | **Not validated at all.** |
| Estimates computed from the earlier labeling run | The per-review labels behind the page were lost; the validated labels are a regenerated set (see HUMAN_VALIDATION.md). |
Recommended interim handling (proposed, not yet done): add a validation banner, present family-level findings first, label issue-level ranks as unvalidated, and soften cut_unflattering's action.

## 6. Limitations of this analysis
* Same 100 reviews used to generate the hypotheses; any improvement measured on them would be optimistic.
* Single human rater with evident noise; no inter-rater reliability.
* My disagreement classification is one reader's judgment, same model family as the labeler.
* Cells are small (12 for cut_unflattering; 1–7 for several issues); the stratified sample is not a population sample.
* The labels validated are a regenerated set; the Opportunities page used the earlier run.
* The mappings and the 63% ceiling are descriptive and not predictions.
