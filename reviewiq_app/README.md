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
