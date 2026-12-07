# v2 instructions and hierarchical classification

**Status (updated): written, applied to the 1,000-review pool, and tested once on a fresh pre-registered sample; criteria met at the family level (87%). See `docs/FINAL_EVALUATION.md`, including why the gain cannot be attributed to the prompt alone. The text below describes the state before that test.** The v2 instructions were written by Claude after
reading the 70 original disagreements. That disagreement analysis was done by the same model family that produces the labels, so
it may be biased toward Claude's own labels and is not ground truth. Only the fresh validation (frozen protocol) can show whether v2 helps.

## What changed (files: `rootcause_v2.py`, `results/prompts/rootcause_v2_instructions.txt`)
| Change | Why (evidence from the original validation) |
|---|---|
| **Step 0 complaint gate** (`states_complaint`; false forces `none_unclear`) | 4 positive reviews were labeled by topic; `none_unclear` was never used by the human. |
| **Primary-issue ladder** (return reason → strongest/first stated → measurable over opinion), plus a runner-up `secondary_issue` | 13 disagreements were different primary choices; in 6, one side's pick was the other's secondary. |
| **Size direction rule** with LARGER/SMALLER wording | 6 reviews had size direction reversed in the human label. |
| **`cut_unflattering` narrowed**: only when shape is the complaint and size, one body area and the photo are not blamed | 1 of 12 uses agreed; 8 of 11 disagreements were definition overlap (size/fit/style). |
| **Boundary rules**: sizing vs fit vs cut vs length; design vs defect; fabric feel vs durability; photo vs style; price; other vs none | The top confusion pairs. |
| **Examples and counterexamples** (20, synthetic; checked not to appear in the dataset) | Calibration without leaking any validation review. |
| **Confidence** (high/low) and **verbatim evidence** (verified in code) | So uncertainty is visible and labels are auditable. |
| Dropped the AI-chosen "lever" | Action is now tied to the family, not to a model guess; actions stay labeled unvalidated recommendations. |

## Hierarchy
Level 1 = the six business families the page already used (Fit & sizing; Fabric & materials; Construction & quality control;
Expectation gap (photos / style); Price & value; Other) plus "No complaint / unclear". Level 2 = the 13 detailed categories (+ `none_unclear`).
The family follows from the detailed choice by a fixed mapping (`rootcause_v2.DETAIL_FAMILY`); the human validation UI uses the same mapping.

## What happened when v2 was applied to the 1,000-review pool (not a validation result)
* Same family as v1: **88.7%**; same detailed category: **77.9%** (11% of reviews moved to a different family).
* `cut_unflattering` 220 → 131; `size_runs_large` 124 → 166; `fit_body_area` 130 → 158; **`other` 15 → 44** (watch: it may be a new catch-all).
* Claude marked **38.2%** of its own v2 labels low-confidence.
* All 1,000 labels passed schema checks, including the verbatim-evidence check. (The agents wrote `review_id` as text; it was converted to an integer. Nothing else was changed.)

## Development-set check (one-time, optimistic, NOT validation)
v2 labels vs the **original human labels** on the original 100 reviews (`results/validation_analysis/v2_on_dev_set.json`):
detailed 31% (v1: 30%), family 54% (v1: 55%). These reviews influenced the v2 instructions, so this setting favors v2 and it still shows
**no improvement**. Reading: the revised wording did not move agreement with the original human labels. Possible reasons, which this data cannot separate:
(a) the original human labels contain rater noise that caps agreement whatever the prompt; (b) v2 does not fix the real boundary problems;
(c) both. The diagnostic re-label exercise (below) is designed to help separate (a) from (b). The prompt was **not** tuned in response, to avoid fitting these 100.
