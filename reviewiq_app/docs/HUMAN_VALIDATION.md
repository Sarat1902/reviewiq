# ReviewIQ Human Validation module

**Question it answers:** when Claude assigns a dissatisfied review a primary root-cause issue, how often does an
independent, blinded human reader assign the same one? (Requested in the instructor's mid-quarter feedback: 100 blinded
human labels, agreement by issue type.)

## How to run it
```bash
cd reviewiq_app
pip install -r requirements.txt
python app.py                      # then open http://127.0.0.1:5055/validate
```
1. Label all 100 reviews (progress autosaves to `results/validation/human_state.json`; revise any time).
2. When 100/100 are answered, press **Review & lock**. Locking is irreversible in the UI.
3. The evaluation report appears, and six CSVs are written to `results/validation/exports/` (also downloadable).
4. Commit `human_state.json` and `exports/` as your evidence.

Tests: `python tests/test_validation.py` (new) and `python tests/test_all.py` (existing, unchanged).

## What you see while labeling
Department, review title and review text only. **Never** shown: star rating, recommended flag, keyword-rule tags,
Claude's labels. Fourteen options: the 13 existing root-cause issues plus `none_unclear`. Definitions are the exact text
Claude's prompt used (`rootcause.ISSUES`), displayed identically on every review, so both labelers apply one codebook.
`none_unclear` = no real complaint, or too unclear to tell. Optional note per review is saved with your label.

## Sampling method (reproducible)
* **Pool:** 1,000 dissatisfied reviews (not recommended or rated 1–2★, with text), drawn earlier by `export_dissatisfied.py`
  (seed 11) and `export_round2.py` (seed 12), class-stratified from 4,210 such reviews.
* **Labels under test:** Claude re-labeled all 1,000 on **2026-12-07** (Claude Code subagents on the committed prompt
  `rootcause.instructions()`; `results/labels/ai_root_cause_labels.json`). See "Provenance" below.
* **Mapping:** Claude's own `text_supports=false` flag ("the text does not describe a problem") is mapped to `none_unclear`;
  otherwise `primary_issue` is used. That gives 14 AI categories.
* **Stratified draw:** `scripts/build_validation_set.py` — seed **20261107**. Each of the 14 AI categories gets
  `min(5, size)` reviews as a floor; the remaining slots are allocated proportionally to the (remaining) category sizes by
  largest remainder; reviews are drawn with `random.Random(seed).sample` on id-sorted lists; presentation order is then
  shuffled with the same generator. Re-running with the same labels file reproduces the identical 100 reviews
  (set hash `dce2a6005dd9e2e6`, checked on rebuild).
* **Weights:** each review carries N_h / n_h (category pool size / category sample size) for the population-weighted figure.
* The per-category allocation is stored in `validation_ai_key.json` and shown in the report; it is not printed in the
  labeling UI.

## Evaluation methodology
Computed only after lock (`validation.py`, pure Python, unit-tested against hand calculations):
* **Overall agreement** = share of 100 reviews where your label equals Claude's mapped category; 90% bootstrap range (2,000 resamples).
* **By issue type** (your label = reference): `human_n`, `ai_n`, matches; *agreement* (= recall: of reviews you put in the
  issue, share Claude also did), *precision* (of Claude's, share you agreed), *F1*. Issues with fewer than 10 of your labels are flagged.
  Macro-F1 averages issues you used; weighted-F1 weights by your counts.
* **Cohen's kappa** (agreement beyond chance, from the confusion margins) with a 90% bootstrap range;
  interpretation bands follow Landis & Koch (a convention, not a test).
* **Confusion matrix** (rows = you, columns = Claude), most frequent confusion pairs, and every disagreement with the
  review text, Claude's secondary issue and specific-problem note.
* **Pool-weighted agreement** re-weights the stratified sample back to the 1,000-review labeled pool.
* **Lenient agreement** also accepts your label if it equals Claude's secondary issue (shows how much disagreement is
  a priority-ordering difference rather than a real miss).

## Blinding and integrity mechanisms
* Items file and AI key file are separate; the labeling API sends only a whitelist of fields (`id, order, cls, title, text`).
* `/api/validate/report` and all evaluation CSVs return 403 until all 100 answers exist and you lock. After lock, answers are rejected (409).
* Tests (`tests/test_validation.py`) assert: no label/rating fields in the labeling payload, 403 before lock, lock refused
  at 99/100, edit allowed before lock and refused after, and that tests never touch `results/validation/human_state.json`.
* The module contains no code path that creates a human label other than your own POST. Test fixtures write only to temp folders.
* **Honest limit of the blinding:** this is a local single-user app. Claude's labels are in `results/validation/validation_ai_key.json`
  in the repo. The software will not show them, but you could open the file. Do not open it before locking.

## Potential biases and limitations
1. **Single rater, not ground truth.** Agreement measures consistency with one person. No inter-human reliability is available;
   a second human on even 30 reviews would show how much disagreement is the taxonomy itself.
2. **Stratified on Claude's label.** Rare categories are over-represented, so overall agreement is *not* the accuracy across
   all reviews; use the pool-weighted figure, and note the pool is the 1,000 sampled reviews, not all 4,210.
3. **Small cells.** With 5–12 reviews per category, per-issue precision/recall/F1 have wide uncertainty; treat as directional.
4. **Spectrum / ambiguous categories.** `cut_unflattering`, `fit_body_area`, `style_dislike` and `size_*` overlap; many
   reviews state two problems. Forced single choice makes some disagreement a priority judgement (see lenient agreement).
5. **Anchoring and familiarity.** You know the category names and have seen the Opportunities page, which was built from
   similar Claude labels. You cannot be fully naive to the taxonomy.
6. **Fatigue / order.** Presentation order is random, so fatigue is spread across categories rather than concentrated.
7. **Text may leak rating.** Some reviews say "5 stars" or "returned it"; blinding hides the fields, not words in the text.
8. **Scope.** Only the dissatisfied root-cause labels are validated: not the praise labels, the 500-review audit, or the keyword rules.
9. **Provenance of the AI labels.** See below; the Opportunities page numbers were computed from an earlier labeling run.

## Provenance of the AI labels (important)
The per-review labels behind the original Opportunities page were not committed and were lost when the working container was
replaced. They were regenerated on 2026-12-07 with the same prompt, sample and model class. The new labels agree with the
earlier 50-review retest labels on **41 of 50 (82%)** on the primary issue (an earlier same-prompt check gave 96%). So
Claude's labels vary between runs, and the figures on the Opportunities page (computed from the first run) may shift slightly
if recomputed. This validation tests the regenerated labels. It is itself evidence about label stability.

## Files
| Path | Purpose |
|---|---|
| `validation.py` | sampling, storage, metrics, CSV export |
| `static/validate.html` | labeling UI + report |
| `scripts/build_validation_set.py` | builds the 100-review set from the labels |
| `results/labels/ai_root_cause_labels.json` | Claude labels, 1,000 reviews |
| `results/validation/validation_items.json` | blind items |
| `results/validation/validation_ai_key.json` | Claude's labels for the 100 (sealed by software, not by encryption) |
| `results/validation/human_state.json` | your answers (created when you start) |
| `results/validation/exports/*.csv` | `human_labels`, `evaluation_summary`, `evaluation_by_issue`, `confusion_matrix`, `disagreements`, `paired_labels` |
| `tests/test_validation.py` | tests |
