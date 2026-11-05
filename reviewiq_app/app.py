"""ReviewIQ v2 - Flask backend. Run:  ANTHROPIC_API_KEY=... python app.py
The API key stays on the server (read from the environment); it is never sent to the browser.
Set REVIEWIQ_MOCK=1 to try the pipeline without a key (labels come from a fake heuristic, clearly marked)."""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory, Response

import ai_audit
import core

HERE = Path(__file__).parent
app = Flask(__name__, static_folder=None)
app.config["MAX_CONTENT_LENGTH"] = 60 * 1024 * 1024

DS = {"data": [], "dq": {}, "csv": "", "name": ""}
OVERRIDE = HERE / "out" / "rules_override.json"


def load_dataset(text: str, name: str):
    data, dq = core.load_csv_text(text)
    DS.update(data=data, dq=dq, csv=text, name=name)


def _override() -> dict:
    return json.loads(OVERRIDE.read_text()) if OVERRIDE.exists() else {"add": {}, "remove": {}}


@app.get("/")
def dashboard():
    html = (HERE / "static" / "dashboard_template.html").read_text()
    csv_text = DS["csv"].replace("</script", "<\\/script")
    html = html.replace("__OVERRIDE__", json.dumps(_override())).replace("__NAME__", DS["name"].replace("\"", "")).replace("__SAMPLE__", csv_text)
    return Response(html, mimetype="text/html")


@app.get("/opportunities")
def opportunities_page():
    return send_from_directory(HERE / "static", "opportunities.html")


@app.get("/api/opportunities")
def opportunities_data():
    p = HERE / "results" / "opportunities.json"
    if not p.exists():
        return jsonify(error="not generated"), 404
    return Response(p.read_text(), mimetype="application/json")


@app.get("/audit")
def audit_page():
    return send_from_directory(HERE / "static", "audit.html")


@app.get("/api/status")
def status():
    mock = os.environ.get("REVIEWIQ_MOCK") == "1"
    return jsonify(api_key_set=bool(os.environ.get("ANTHROPIC_API_KEY")), mock_mode=mock, model=ai_audit.DEFAULT_MODEL,
                   dataset=dict(name=DS["name"], rows=len(DS["data"]), rows_with_text=sum(1 for d in DS["data"] if d["text"]), dq=DS["dq"]),
                   rules_override=_override(), has_results=(HERE / "out" / "results.json").exists() or (HERE / "results" / "agent_results.json").exists())


@app.post("/api/dataset")
def upload_dataset():
    f = request.files.get("file")
    if not f:
        return jsonify(error="no file"), 400
    try:
        load_dataset(f.read().decode("utf-8", errors="replace"), f.filename)
    except core.DatasetError as e:
        return jsonify(error=str(e)), 400
    return jsonify(ok=True, rows=len(DS["data"]), dq=DS["dq"])


@app.post("/api/run")
def run():
    if ai_audit.STATE["status"] == "running":
        return jsonify(error="a run is already in progress"), 409
    body = request.get_json(silent=True) or {}
    n = max(20, min(int(body.get("n", 1500)), 5000))
    mock = os.environ.get("REVIEWIQ_MOCK") == "1"
    if not mock and not os.environ.get("ANTHROPIC_API_KEY"):
        return jsonify(error="ANTHROPIC_API_KEY is not set on the server. Set it and restart, or start with REVIEWIQ_MOCK=1 to test without AI."), 400
    rules = core.load_rules()
    t = threading.Thread(target=ai_audit.run_audit, args=(DS["data"], rules, n, ai_audit.DEFAULT_MODEL, mock), daemon=True)
    t.start()
    return jsonify(ok=True, n=n)


@app.get("/api/progress")
def progress():
    return jsonify({k: v for k, v in ai_audit.STATE.items()})


@app.get("/api/results")
def results():
    p = HERE / "out" / "results.json"
    if not p.exists():  # fall back to the committed, agent-labeled results (works with no API key)
        p = HERE / "results" / "agent_results.json"
    if not p.exists():
        return jsonify(error="no results yet"), 404
    return Response(p.read_text(), mimetype="application/json")


@app.post("/api/apply_rules")
def apply_rules():
    """Save keyword edits the user ticked on the audit page. Dashboard + future audits use them."""
    body = request.get_json(force=True)
    base = core.load_rules(HERE / "rules.json")
    cur = _override()
    for kind in ("add", "remove"):
        for cat, kws in (body.get(kind) or {}).items():
            if cat not in base:
                return jsonify(error=f"unknown category {cat}"), 400
            cur.setdefault(kind, {}).setdefault(cat, [])
            cur[kind][cat] = sorted(set(cur[kind][cat]) | {str(k).lower().strip() for k in kws if str(k).strip()})
    OVERRIDE.parent.mkdir(exist_ok=True)
    OVERRIDE.write_text(json.dumps(cur, indent=1))
    return jsonify(ok=True, override=cur)


@app.post("/api/reset_rules")
def reset_rules():
    if OVERRIDE.exists():
        OVERRIDE.unlink()
    return jsonify(ok=True)


def create():
    p = HERE / "data" / "reviews.csv"
    if p.exists():
        load_dataset(p.read_text(encoding="utf-8", errors="replace"), p.name)
    return app


if __name__ == "__main__":
    create()
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5055)), debug=False)
