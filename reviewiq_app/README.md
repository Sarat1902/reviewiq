# ReviewIQ — final submission status

**Hosted public demo:** **https://reviewiq-cl7z.onrender.com** (guide: `/demo`); hosted-mode behavior and limits are in `docs/HOSTED_DEMO.md` (live AI and human-label creation are unavailable there).

**Frozen.** Final application state: commit `dc1b1fd` (later commits change documentation references only). Fresh pre-registered validation: **87% family-level agreement** (lower 90% bound 80.5%) and **80% detailed-category agreement**; both frozen success criteria passed. Original baseline: 30%. The gain cannot be attributed to the prompt alone (different sample and interface); one human rater; recommendations unvalidated.
Start with `docs/SUBMISSION_SUMMARY.md`. Tests: `python tests/test_all.py && python tests/test_validation.py && python tests/test_evidence_integrity.py && python tests/test_v2_and_sets.py`.

| Page | URL |
|---|---|
| Dashboard | `/` |
| AI audit | `/audit` |
| Opportunities (v2) / previous (v1) | `/opportunities` / `/opportunities/v1` |
| Human validation: original / fresh / re-label | `/validate` / `/validate?set=fresh` / `/validate?set=rediag` |

Artifact-to-commit map: `docs/VERSIONING.md`.

---

# ReviewIQ v2 — AI audit backend

```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY=sk-ant-...      # stays on the server, never sent to the browser
python app.py                            # http://127.0.0.1:5055  (dashboard)  /audit  (AI audit)
```
No key? `REVIEWIQ_MOCK=1 python app.py` runs the pipeline with a fake heuristic labeler (clearly marked MOCK) — for testing only.

Tests (no key needed): `python tests/test_all.py`

What the AI audit automates: (1) false-positive rate of each keyword category and keyword, (2) phrases the rules miss + what the "Other negative" reviews are about, (3) department x category rates, (4) star rating vs. text sentiment (is 3★ neutral?), (5) human spot-check lists, (6) one-click apply of approved keyword edits to the dashboard.
Model: `claude-opus-5-5` (override with `REVIEWIQ_MODEL`). Labels are cached in `out/` so re-runs only pay for new reviews.

## No API key? (class use)
`results/agent_results.json` holds a pre-computed audit: 500 reviews were labeled by Claude Code subagents (not the API), then analyzed by the same code. With no key set, `/audit` shows these saved results; only the **Run audit** button needs a key.
Regenerate with agents: `python scripts/export_sample.py 500 50 <dir>` -> have agents label each chunk -> `python scripts/ingest_agent_labels.py 500 <labels_dir> "<labeler>"`.

## Opportunities page (`/opportunities`)
Turns reviews into "what to fix first". Measured parts use all 23,486 reviews (class/product recommendation gaps). Root-cause parts come from 500 dissatisfied reviews (class-stratified) labeled by agents using `rootcause.py`'s taxonomy, then scaled to the 4,210-review population with bootstrap ranges.
Rebuild: `scripts/export_dissatisfied.py`, `scripts/export_round2.py`, `scripts/export_praise.py` -> agents label chunks -> `python opportunities.py <rc1_dir> <rc2_dir> <praise_dir> "<labeler>"`. Current results: 1,000 dissatisfied + 300 happy reviews labeled.


## Human validation (blinded labeling)
Open `/validate` after starting the app. See `docs/HUMAN_VALIDATION.md` (method, seed, biases) and `docs/DECISION_LOG.md`.

### Iteration 2 (v2 instructions, fresh validation)
- `/opportunities` = v2 (families first, unvalidated, sampling ranges only); `/opportunities/v1` = preserved previous version.
- Fresh blinded validation: `/validate?set=fresh` (110 items: 100 scored + 10 repeats). Diagnostic re-label: `/validate?set=rediag` (40 items).
- Read `docs/FRESH_VALIDATION_PROTOCOL.md` first (criteria frozen), then `docs/V2_INSTRUCTIONS_AND_HIERARCHY.md`, `docs/REDIAGNOSTIC_EXERCISE.md`, `docs/VERSIONING.md`.
- Tests: `python tests/test_all.py && python tests/test_validation.py && python tests/test_evidence_integrity.py && python tests/test_v2_and_sets.py`

### Final evaluation
See `docs/FINAL_EVALUATION.md` (fresh pre-registered test: 87% family-level agreement, criteria met; attribution caveats included). Development is frozen.
