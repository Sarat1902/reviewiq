# Hosted demo — what runs, what does not, how it is deployed

**Purpose.** The course requires a publicly reachable application (no install, login or API key). The hosted demo is the same Flask app, started with `REVIEWIQ_HOSTED=1` (entry point `wsgi.py`). No analysis code, prompt, taxonomy, label or evidence file was changed for hosting.

**Live URL:** https://reviewiq-cl7z.onrender.com — verified 2026-12-11 from a cookie-less browser session: dashboard, filters, CSV upload (20-row, 200-row and invalid files), audit page, Opportunities V1/V2, original and fresh validation reports (deployed `paired_labels.csv` is byte-identical to the committed evidence), `/demo`; no console errors; `/api/run` and label writes return 403 as designed.

## Hosting choice
Render (free web service, Python) deployed from this repository via `render.yaml`. Reasons: the app is a single Flask process with in-memory state and a 10 MB CSV in the repo; Render needs no code changes beyond a production server (gunicorn), deploys straight from GitHub, and gives a stable `https://….onrender.com` URL. A `Dockerfile` (port 7860) is included as a fallback for any container host (e.g. Hugging Face Spaces). Trade-off: on the free plan the service sleeps after ~15 minutes idle, so the first request after a pause can take ~1 minute.

## Hosted-mode behavior (all in `app.py`, additive; local behavior unchanged)
| Area | Hosted behavior | Why |
|---|---|---|
| Live AI (`/api/run`) | Disabled, HTTP 403 with an explanation. No API key exists on the server; mock mode is ignored. | Honest disclosure: all AI labels shown were generated earlier and saved in `results/`. |
| CSV upload on dashboard | Works; parsed and analyzed with the keyword rules **in the visitor's browser**. | That is the supported workflow. |
| CSV upload on audit page (`/api/dataset`) | Validated and reported, **not stored**; does not replace the shared server dataset. | A public visitor must not change what other visitors see. |
| Keyword edits (`/api/apply_rules`, `/reset_rules`) | Kept per visitor (cookie, in memory only; nothing written to disk). | Same isolation reason. |
| Human validation (`answer`, `lock`) | Disabled (HTTP 403) for all sets. Locked reports and CSV exports remain viewable. | Preserves the validation evidence; `rediag` was never completed and stays gated. |
| Extras | `/healthz`, `/demo` (test guide), `/samples/*` (three whitelisted sample files), gzip for large text responses (dashboard 10 MB → ~3 MB). | Reliability and testability. |

## Secrets
None are required or configured. `ANTHROPIC_API_KEY` is intentionally **not** set on the hosted server and is not in any file. (If you ever want live AI on a host, set it only as a host-side environment variable, never in the repo or frontend, and remove the `/api/run` hosted guard deliberately.)

## What is unavailable in the hosted version
1. Running a new AI (Claude) audit or classifying uploaded data with AI.
2. Creating, editing or locking human validation labels.
3. Persistence of any visitor state beyond the browser session / server restart.

## Tests
`python tests/test_hosted.py` (also collected by pytest) runs the app in hosted mode and checks the items above, including that no request modifies the validation evidence. Full suite: `python -m pytest tests -q`.

## Redeploy
Render dashboard → New → Blueprint → select this repo (reads `render.yaml`), or: build `pip install -r requirements-hosted.txt`, start `gunicorn -c gunicorn.conf.py wsgi:app`, root directory `reviewiq_app`.
