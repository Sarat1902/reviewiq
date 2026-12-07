# Blinded re-label exercise (diagnostic only)

**Not independent validation. Does not replace or modify the original 30% result.** Same rater, reviews seen before,
Claude-selected items. Purpose: learn how much of the original disagreement is rater inconsistency.

## Set
40 reviews, shuffled: the **29** whose original human label the reader judged to contradict the text, plus **11 controls**
chosen at random (seed 20261209) from the 30 reviews where you and Claude originally agreed. You are not told which are which.
Same 14 categories, same wording, same (alphabetical) option order as the original, so the exercise measures the original conditions.
The reader that flagged the 29 is Claude, the same model family as the labeler; the flagging is a judgment, not ground truth,
and 0 flagged cases were counted as Claude errors, which should be treated with suspicion.

## How to run
`python app.py` → open `http://127.0.0.1:5055/validate?set=rediag` → label all 40 → Review & lock. The report compares your new labels
with your original labels and with Claude's, separately for flagged and control reviews, and lists every changed answer.
Exports are saved in `results/validation_rediag/exports/`. Commit `human_state.json` and `exports/`.

## How to read it
* Controls that you now change show how unstable your labeling is in general (a floor for noise).
* Flagged reviews you change, and especially change toward Claude's label, support the "rater noise" explanation; flagged reviews you keep support "the original label was a deliberate reading".
* Either way it is small (40 items, one rater) and descriptive. It cannot show who is right.

## Order effect (decide before you start)
If you do this **after** the fresh validation, you will have learned the v2 rules, so your answers no longer match the original conditions.
If you do it **before**, you may see your own earlier inconsistencies when you lock, which could change how you label the fresh set.
Recommendation: label the **fresh set first** (it is the pre-registered test), then this exercise, and say in your write-up that the exercise came second.
