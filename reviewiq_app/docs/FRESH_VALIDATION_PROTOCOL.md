# Fresh validation protocol (FROZEN before the sample was drawn or labeled)

Frozen 2026-12-07. This file, `results/validation_fresh/criteria.json`, `rootcause_v2.py` and
`results/prompts/rootcause_v2_instructions.txt` are committed **before** the fresh sample is drawn and **before** Claude labels it.
The build script refuses to run if any of them has uncommitted changes, and records the commit hash that froze them in the
sample key. **Criteria are not changed after seeing results.** If the criteria are not met, that is the result.

## Purpose
Test the revised (v2) instructions and two-level taxonomy on reviews that played no part in building or tuning them,
using blinded human labels. This is the only evaluation from which a generalizable claim about v2 may be made.
The original 100-review result (30% agreement) stays the baseline for v1 and is not altered.

## Population and sample
* **Population:** dissatisfied reviews with text (not recommended, or rating ≤ 2): 4,210 reviews.
* **Excluded (development material):** the 1,000-review pool that v1 and v2 labels, the Opportunities page, the disagreement
  analysis and the prompt revisions were built on. This pool contains the original 100 validation reviews. Remaining: **3,210** reviews.
* **Method:** simple random sample of **100** from the 3,210, `random.Random(20261208).sample` over id-sorted reviews (seed 20261208).
  Simple random (not stratified), so the family-level agreement is a representative estimate for dissatisfied reviews without weights.
  Cost: small categories will have few reviews, so per-category results are descriptive and flagged when n < 10.
* **Repeats:** 10 of the 100 (same seed rule) are shown a second time, at least 30 positions later, to measure the rater's own
  consistency. Repeats are **not scored** against Claude. The rater therefore labels 110 items.
* Sample ids are committed in `results/validation_fresh/sample_ids.json` before labeling.

## Labeling
* **Claude:** the frozen v2 instructions (hash below), labeled by Claude Code subagents (model: sonnet), reading each review, no star rating shown, no keyword code. Run after this protocol is committed. Labels stay sealed until you lock.
* **Human (you):** the same blinded app, `/validate?set=fresh`. Shown department, title, text only. Step 0 gate, then one detailed category (grouped under its family), optional second issue, optional note. The family is derived from your detailed choice by the fixed mapping in `rootcause_v2.py`. The labeling rules shown on screen are the same rules Claude's prompt contains.
* **Claude is not told the validation purpose of the sample.** The human sees no Claude output until lock.

## Categories and mapping (fixed)
Family (Level 1) ← detailed category (Level 2):
* Fit & sizing ← size_runs_small, size_runs_large, length_wrong, fit_body_area, cut_unflattering
* Fabric & materials ← fabric_thin_sheer, fabric_feel, fabric_durability
* Construction & quality control ← construction_defect
* Expectation gap (photos / style) ← looks_different_than_photo, style_dislike
* Price & value ← price_value
* Other ← other
* No complaint / unclear ← none_unclear

Full definitions, ladder, boundary rules and examples: `results/prompts/rootcause_v2_instructions.txt`.

## Metrics and success criteria (pre-declared)
Scored on the 100 non-repeat reviews, Claude's primary issue vs your primary issue:

| Metric | Level | Role |
|---|---|---|
| Family-level agreement | 7 family categories | **Criterion 1: ≥ 80%** |
| Lower bound of the 90% Wilson interval for family-level agreement | 7 family categories | **Criterion 2: ≥ 70%** |
| Detailed-category agreement | 14 categories | Reported separately, **no pass/fail** |
| Cohen's kappa (90% bootstrap range) | family and detail | Reported |
| Macro F1; per-category precision, recall, F1 with counts | family and detail | Reported |
| Complaint-gate 2×2; agreement by Claude's confidence | | Reported |
| Own consistency on 10 repeats | family and detail | Reported |

**Pass = both criteria met.** With n = 100 the Wilson lower bound is 0.705 at 78/100 and 0.727 at 80/100, so criterion 1 (≥ 80 of 100) is the binding one.
Detailed-category agreement will probably be lower than family-level agreement; this is expected and is not a criterion.

## What will NOT be done
* No change to prompts, mapping, categories or criteria after Claude labels this sample or after you start labeling.
* No re-labeling of this same sample with a revised prompt and calling the result validation. If v2 fails, a revision needs a new fresh sample.
* No post-hoc mapping presented as a result. Any extra analysis is labeled exploratory.

## Honest limits
Single human rater (a human-human ceiling is unknown; the repeats give only a partial check). Agreement with one person is not
objective truth. The disagreement analysis of the original result was done by Claude, the same model family that produced the
labels, so it may be biased toward Claude's labels and is not ground truth. Subagent labeling may vary run to run (earlier measured: 82% agreement between two runs of the same prompt on the primary issue).

## Frozen artifacts (SHA-256)
| File | SHA-256 |
|---|---|
| results/prompts/rootcause_v2_instructions.txt | 953960ef8c3b9526bc7084afc15b60af7176f55643e1f366fc7ca77adbede87c |
| results/prompts/agent_wrapper_prompt.txt | 6b46ae24a83268f1ac479a25e662a8dfc6923cd8952f58ee45ce173e2afa136c |
| rootcause_v2.py | 7b3b2f521e477ebbd49781cdd70c6d5cdc7576acf6a533b4df2232f9dda7fe38 |
| results/validation_fresh/criteria.json | 3d4c143d90af96a51f62fafa20d69e02d5a799eb704e267e97509592f1b277f6 |
