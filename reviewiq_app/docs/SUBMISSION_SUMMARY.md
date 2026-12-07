# ReviewIQ — submission summary

ReviewIQ analyzes the Kaggle Women's E-Commerce Clothing Reviews data (23,486 reviews) and turns dissatisfied reviews into
prioritized business opportunities. Final frozen application state: commit `dc1b1fd` (any later commit changes documentation references only). Development is frozen.

## What the application does
* **Dashboard (`/`)**: dataset overview, rating-based sentiment (labeled as a baseline), transparent keyword complaint categories, filters, review explorer, CSV upload.
* **AI audit (`/audit`)**: compares keyword rules with Claude labels on a stratified sample (agent-labeled results committed; no API key needed to view).
* **Opportunities (`/opportunities`, v2)**: business families first (Fit & sizing, Fabric & materials, Expectation gap, Construction & QC, Price & value, Other), an explorer of 14 detailed categories, real customer quotes with the evidence phrase highlighted, MEASURED vs AI-DERIVED vs RECOMMENDATION tags, a validation panel, sampling-only ranges, and a v1/v2 comparison. The previous version is kept at `/opportunities/v1`.
* **Human validation (`/validate`, `?set=fresh`, `?set=rediag`)**: blinded one-review-at-a-time labeling, save and revise, lock-then-reveal evaluation, CSV exports.

## The validation story
1. **Original failure.** 100 blinded human labels against Claude's 13-issue labels: **30% agreement**, kappa 0.25, macro F1 0.28. `cut_unflattering`, the top-ranked opportunity, had **8.3% precision** (1 of 12). Preserved unchanged as the baseline (`3c1d10d`).
2. **Diagnosis** (`a62177e`; by Claude, the same model family as the labeler, so possibly biased and not ground truth): of 70 disagreements, 29 human labels appeared to contradict the text, 23 were overlapping definitions, 13 were different primary-issue choices, 4 were positive reviews, 1 ambiguous.
3. **Revised approach** (`0a415ae`, `312b1f6`): v2 instructions (complaint gate, primary-issue ladder, size-direction rule, narrowed `cut_unflattering`, boundary rules, 20 synthetic examples) and a two-level hierarchy (existing business families → detailed categories). A development-set check showed no improvement against the original human labels (31% detailed, 54% family), so no tuning was done on those 100.
4. **Pre-registered fresh test.** Criteria frozen in `0a415ae` before the sample was drawn: family agreement ≥ 80% and lower 90% Wilson bound ≥ 70%. Sample: 100 reviews drawn by seed from dissatisfied reviews outside the development pool (+10 unscored repeats). Your locked labels: `7f3afdd`.

## Verified fresh results (recomputed from `paired_labels.csv`, matches the app export)
| | Result |
|---|---|
| Family-level agreement | **87/100 = 87.0%**, 90% Wilson 80.5%–91.6% |
| Criterion 1 (≥ 80%) | **Passed** |
| Criterion 2 (lower bound ≥ 70%) | **Passed** (80.5%) |
| Detailed-category agreement (reported separately) | **80.0%** (72.7%–85.8%) |
| Cohen's kappa | 0.786 family, 0.778 detailed |
| Macro F1 | 0.801 family, 0.788 detailed |
| Rater consistency on 10 repeats | 10/10 family, 10/10 detailed |
| Fit & sizing | F1 92.3%; 54 of 58 human-identified complaints correctly classified |
| `cut_unflattering` | precision 84.6% (11/13; 90% interval 62.5%–94.8%) vs 8.3% originally |

**Category-level performance** (precision / recall, your n): Fit & sizing 91.5% / 93.1% (58); Fabric & materials 93.8% / 78.9% (19); Expectation gap 81.8% / 64.3% (14);
Construction & QC 83.3% / 100% (5); No complaint 66.7% / 100% (2); Other 25% / 100% (1); Price & value 100% / 100% (1).
Detailed weak spots: `fit_body_area` F1 61%, `style_dislike` recall 33% (n 6), `fabric_feel` recall 62.5%. Full tables: `results/validation_fresh/exports/`, `docs/FINAL_EVALUATION.md`.

## Exploratory: Claude's confidence flag and human-in-the-loop use (post-hoc, not pre-registered)
| Claude's self-reported flag | Reviews | Family agreement | Detailed agreement |
|---|---|---|---|
| High | 57 | 96.5% | 91.2% |
| Low | 43 | 74.4% | 65.1% |

11 of the 13 family-level disagreements were low-confidence. The flag is an ordinal, model-reported indicator, **not a calibrated probability**.
Implication (a hypothesis, untested): accept high-confidence labels automatically (about 57% of reviews, about 96% family agreement) and route low-confidence labels to a person.
This needs a new pre-registered sample to confirm the flag behaves the same way on new reviews and that routed reviews are resolved correctly.

## Remaining limitations
* **The 30% → 80% improvement is not attributable to the prompt alone.** The two tests differ in sample (stratified toward rare categories vs simple random), interface (no rules on screen vs gate, rules and grouped options), rater behavior (`cut_unflattering` used once vs 15 times), and AI labeling run; the human saw the same rules the AI follows, which raises agreement by construction.
* One human rater, one sample of 100. Agreement is with one person, not objective truth; intervals are about ±6–7 points. Families with 1–5 reviews (Price & value, Other, No complaint, Construction) have unreliable per-category numbers.
* Scope: dissatisfied reviews with text, primary issue only. Praise labels, keyword rules and **recommended actions were not validated**. The Opportunities ranges are sampling ranges and do not include classification error (about 13% of fresh reviews differed in family).
* The diagnostic re-label exercise that would help separate rater noise from prompt effects was **not done**.
* Claude labels vary between runs (82% primary-issue agreement between two runs of the v1 instructions on 50 reviews).
* The disagreement analysis was written by the same model family as the labeler and is not ground truth.
* No sales, returns, price or revenue data exist; nothing here is a dollar estimate.

## Where everything is
`docs/DECISION_LOG.md` (dated log, 54+ entries), `docs/VERSIONING.md` (artifact-to-commit map), `docs/FINAL_EVALUATION.md`, `docs/VALIDATION_FINDINGS.md`,
`docs/FRESH_VALIDATION_PROTOCOL.md` (frozen), `docs/V2_INSTRUCTIONS_AND_HIERARCHY.md`, `docs/HUMAN_VALIDATION.md`, `docs/REDIAGNOSTIC_EXERCISE.md`.
