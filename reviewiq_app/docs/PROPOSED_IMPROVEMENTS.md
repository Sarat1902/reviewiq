# Proposed improvements — NOT YET IMPLEMENTED (awaiting your approval)

Nothing here has been applied to prompts, taxonomy, code or the Opportunities page. Proposals respond to the findings in
`VALIDATION_FINDINGS.md`. The original 100 reviews become a **development set** (they may guide revisions); they must never be
used to claim improved accuracy.

## A. Clearer classification instructions (for both Claude and the human labeler)
1. **Gate first: "Does the customer state any problem?"** If no (positive review, or only "just ok" with no reason), choose `none_unclear`.
   Evidence: 4 positive reviews were labeled by topic; `none_unclear` was never used.
2. **Primary-issue ladder** (apply in order, stop at first match):
   a. The cause the customer says made them return/give up or lose the recommendation ("so I sent it back because…").
   b. Otherwise the problem stated most strongly or first, in the customer's own words, not an inferred cause.
   c. If two problems are equally strong: prefer the one with a *measurable* statement (size direction, length, a defect) over an opinion (unflattering, not me).
   d. Record the runner-up as the secondary issue (always, when one exists).
   Evidence: 13 disagreements were different primary choices, 6 where one labeler's pick was the other's secondary.
3. **Size direction rule with examples:** `size_runs_small` = garment is too small/tight (customer needs a larger size or can't fit);
   `size_runs_large` = too big/baggy (needs a smaller size). Show "runs small → needs a bigger size" next to the labels in the UI and keep the options in a fixed, logical order (not alphabetical).
   Evidence: 6 direction reversals.
4. **Narrow `cut_unflattering`:** use it only when the customer says shape/proportion/drape looks bad **and does not attribute it to size** ("too big", "boxy because oversized" → `size_runs_large`; "gaping at bust/armhole" → `fit_body_area`; "just not for me" → `style_dislike`).
5. **Separate `looks_different_than_photo` from `style_dislike`:** the first requires an explicit comparison to the photo/listing/description (color, fabric, length, features); otherwise `style_dislike`.
6. **Define `other` vs `none_unclear` without overlap:** `other` = a real, named problem outside the list (shipping, wrong/used item, packaging, hard to put on, no lining, missing feature); `none_unclear` = no problem stated or unreadable.
7. **Add a boundary example pair for each of the top confusions** (style vs photo; size small vs large; size vs length; large vs cut; construction vs cut; durability vs feel) written from reviews **outside** the 100 and outside the future test sample.
8. **Consider two optional new subcategories** shown by the data: "lining/usability" (no lining, 20 minutes to put on) and "stretch/elasticity" (no elasticity), currently forced into other labels.

## B. Hierarchical classification
* **Level 1 (who acts):** reuse the families the page already has: Fit & sizing (size/measurement team), Fabric & materials (sourcing), Expectation gap (listing: photos/style copy), Construction & QC, Price & value, Other/none.
  Rationale: Level-1 agreement was 56% versus 30% flat, and the page already presents these families, so no re-scoping.
  The alternative that splits Shape & style scored lower (50%), so I do **not** propose it as the primary hierarchy; it can be tested again as a candidate.
* **Level 2 (what exactly):** the 13 existing issues (plus the two optional subcategories in A8), reported as detail inside a family, **not** ranked across families until validated.
* **Model output:** primary issue + secondary issue + `confidence` (high/low) + `states_complaint` (yes/no). Report prevalence two ways: *primary* and *any mention*. This avoids pretending that one forced choice is the reviewer's "real" issue.
* **Reporting rule:** the page ranks Level 1 first; Level 2 appears with its validated agreement and an "unvalidated" tag if below a stated threshold.

## C. Fresh, independent validation (no reuse of the original 100)
* **Pre-registration before any sampling:** commit (with a git timestamp) the frozen prompt, taxonomy, mapping, sample size, seed rule, metrics and pass/fail criteria. Nothing changes after the commit.
* **Sample:** draw from the **3,210 dissatisfied reviews not in the 1,000-review pool** (4,210 minus 1,000), excluding the original 100, with a new seed. Re-run Claude on them *after* the freeze.
  Stratify on Claude's **Level-1 family**, 20–25 reviews per family (about 120–150 total), plus ~15 reviews drawn at random (unstratified) to estimate the population-level rate.
* **Human labeling:** same blinded app. Add: a gate question; revised definitions; 10 calibration reviews (not in the test set) before starting; a logical option order; 10 repeated reviews to measure the human's own test-retest agreement; an optional secondary-issue pick.
  If a second person can label even 40 reviews, report human-human kappa, which sets the realistic ceiling for human-AI agreement.
* **Pre-declared success criteria (for you to set before sampling):** my suggestion is Level-1 agreement with the *lower* 90% bound ≥ 70% and Level-2 reported but not gated; 80% is a fair aspiration but should be judged against the human-human ceiling.
* **Reporting:** pre-registered numbers only; any post-hoc mapping or exclusion labeled exploratory; both the development-set and test-set results shown side by side.

## D. Opportunities page (after your approval)
Add a validation banner with the 30% / 56% figures; lead with family-level findings; mark issue-level ranks and the cut_unflattering action as "unvalidated"; remove or soften "treat as a design problem" until revalidated; note that ranges reflect sampling error only.

## E. Decision for you (changes what happens next)
1. Should the 29 text-contradicting labels be **re-adjudicated by you** (blind to both original labels, saved as a *separate* file, never overwriting the originals) to check how noisy the reference is? Recommended: it is the cheapest way to learn whether 30% is mostly rater noise.
2. Which pass criteria will you commit to for the fresh sample?
3. May I implement A, B and D now, and prepare (not run) C?
