# Versioning and preservation

Everything below is preserved in git. Checksums for the files marked ✔ are enforced by `tests/test_v2_and_sets.py`
(`results/PRESERVED_SHA256.txt`) and, for the original evidence, `tests/test_evidence_integrity.py`.

| Artifact | Location | Commit that introduced it |
|---|---|---|
| Original human labels, AI labels, evaluation exports (30% baseline) ✔ | `results/validation/` | `3c1d10d` (user push), module `cc8d508` |
| Disagreement analysis (reader = Claude, not ground truth) ✔ | `results/validation_analysis/` | `a62177e` |
| v1 prompt (as used for the regenerated v1 labels) ✔ | `results/prompts/rootcause_v1_instructions.txt` | this iteration |
| v1 labels, 1,000 reviews (regenerated 2026-12-07) ✔ | `results/labels/ai_root_cause_labels.json` | `cc8d508` |
| v1 Opportunities data (original run) ✔ | `results/opportunities.json`; page at `/opportunities/v1` | earlier |
| v2 prompt, wrapper prompt ✔ | `results/prompts/rootcause_v2_instructions.txt`, `agent_wrapper_prompt.txt` | `0a415ae` |
| v2 labels, 1,000-review pool ✔ | `results/labels/v2/ai_labels_v2_pool1000.json` | `0a415ae` |
| Fresh-validation protocol and criteria (frozen) ✔ | `docs/FRESH_VALIDATION_PROTOCOL.md`, `results/validation_fresh/criteria.json` | `0a415ae` (before the sample was drawn) |
| Fresh sample ids, blind items, sealed key, Claude v2 labels | `results/validation_fresh/` | this iteration (after `0a415ae`) |
| Diagnostic re-label set | `results/validation_rediag/` | this iteration |
| v2 Opportunities data and page | `results/opportunities_v2.json`, `static/opportunities.html` | this iteration |

Order of events for the fresh validation (verifiable with `git log`): protocol and criteria frozen (`0a415ae`) → sample drawn →
Claude labels the sample with the frozen instructions → sealed key committed → **your blinded labeling** → lock → report.
The key records the protocol commit hash. The build script refuses to run if frozen files have uncommitted changes.
Later work that changes the prompt or taxonomy must create a new version (v3) and a new fresh sample; it must not overwrite v2.

## Added with the fresh result
| Artifact | Location | Commit |
|---|---|---|
| Locked fresh human labels and exports ✔ | `results/validation_fresh/human_state.json`, `exports/` | `7f3afdd` (user push, unmodified) |
| Independent recomputation of the fresh result | `scripts/final_evaluation.py`, `results/final_evaluation/summary.json` | this commit |
| Fresh-evidence checksums ✔ | `results/validation_fresh/EVIDENCE_SHA256.txt` | this commit |
| Final evaluation write-up | `docs/FINAL_EVALUATION.md` | this commit |

## Final map (chronological)
| Commit | What |
|---|---|
| `3c1d10d` | Original human validation evidence (locked, unmodified): the 30% baseline |
| `cc8d508` | Human Validation module, regenerated v1 labels for the 1,000-review pool |
| `a62177e` | Post-hoc analysis of the 70 disagreements, evidence checksums |
| `0a415ae` | v2 instructions, v2 pool labels, fresh-validation protocol and criteria FROZEN (before the sample was drawn) |
| `312b1f6` | Fresh sample drawn and Claude-labeled (sealed), v2 Opportunities page, diagnostic re-label set |
| `7f3afdd` | Fresh validation evidence (locked, unmodified) |
| `64683cc` | Independent recomputation, final evaluation documentation |
| `dc1b1fd` | Final frozen application state: submission summary, final checksum manifest, Opportunities page shows both criteria passed. (A git tag could not be pushed from the build environment; create it with `git tag -a submission-v1 dc1b1fd && git push origin submission-v1`.) |
Checksums: `results/PRESERVED_SHA256.txt`, `results/validation_analysis/EVIDENCE_SHA256.txt`, `results/validation_fresh/EVIDENCE_SHA256.txt`, `results/FINAL_SUBMISSION_SHA256.txt`.
