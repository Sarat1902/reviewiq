"""ReviewIQ v2 - Flask backend. Run:  ANTHROPIC_API_KEY=... python app.py
The API key stays on the server (read from the environment); it is never sent to the browser.
Set REVIEWIQ_MOCK=1 to try the pipeline without a key (labels come from a fake heuristic, clearly marked)."""
from __future__ import annotations

import gzip
import json
import os
import secrets
import threading
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory, Response, g

import ai_audit
import core
import validation
import validation_sets

HERE = Path(__file__).parent
app = Flask(__name__, static_folder=None)
# REVIEWIQ_HOSTED=1 is the public-demo mode: read-only evidence, no live AI calls, per-visitor state (see docs/HOSTED_DEMO.md).
HOSTED = os.environ.get("REVIEWIQ_HOSTED") == "1"
app.config["MAX_CONTENT_LENGTH"] = (15 if HOSTED else 60) * 1024 * 1024
HOSTED_READONLY_MSG = ("This is the public hosted demo: the validation evidence is read-only, so labels cannot be created, changed or locked here. "
                       "The completed original and fresh validation results are viewable. To run the labeling workflow, run the app locally (see README).")
HOSTED_NO_AI_MSG = ("Live AI analysis is not available in the hosted demo (no API key is configured on the server, by design). "
                    "The page shows previously generated classifications. To run a new AI audit, run the app locally with your own ANTHROPIC_API_KEY.")
_SESS_OVERRIDES: dict = {}     # hosted mode only: keyword-rule edits are kept per visitor (cookie), never shared or written to disk

DS = {"data": [], "dq": {}, "csv": "", "name": ""}
OVERRIDE = HERE / "out" / "rules_override.json"


def load_dataset(text: str, name: str):
    data, dq = core.load_csv_text(text)
    DS.update(data=data, dq=dq, csv=text, name=name)


def _sid() -> str:
    sid = request.cookies.get("riq_sid")
    if not sid or len(sid) != 32:
        sid = g.new_sid = secrets.token_hex(16)
    return sid


@app.after_request
def _after(resp):
    if getattr(g, "new_sid", None):
        resp.set_cookie("riq_sid", g.new_sid, max_age=86400, samesite="Lax", httponly=True)
    # gzip big text responses (the dashboard embeds the full dataset, ~10 MB); never touches file/passthrough responses
    if (not resp.direct_passthrough and resp.status_code == 200 and "gzip" in request.headers.get("Accept-Encoding", "")
            and resp.mimetype in ("text/html", "application/json", "text/csv") and "Content-Encoding" not in resp.headers):
        data = resp.get_data()
        if len(data) > 1024:
            resp.set_data(gzip.compress(data, 5))
            resp.headers["Content-Encoding"] = "gzip"
            resp.headers["Vary"] = "Accept-Encoding"
    return resp


@app.get("/healthz")
def healthz():
    return jsonify(ok=True, hosted=HOSTED, rows=len(DS["data"]))


@app.get("/demo")
def demo_page():
    return send_from_directory(HERE / "static", "demo.html")


@app.get("/samples/<name>")
def samples(name):
    if name not in ("sample_real_reviews_200.csv", "sample_minimal_columns_20.csv", "invalid_missing_columns.csv"):
        return jsonify(error="unknown sample"), 404
    return send_from_directory(HERE / "samples", name, mimetype="text/csv", as_attachment=True)


def _override() -> dict:
    if HOSTED:
        return _SESS_OVERRIDES.get(request.cookies.get("riq_sid", ""), {"add": {}, "remove": {}})
    return json.loads(OVERRIDE.read_text()) if OVERRIDE.exists() else {"add": {}, "remove": {}}


@app.get("/")
def dashboard():
    html = (HERE / "static" / "dashboard_template.html").read_text()
    csv_text = DS["csv"].replace("</script", "<\\/script")
    html = html.replace("__OVERRIDE__", json.dumps(_override())).replace("__NAME__", DS["name"].replace("\"", "")).replace("__SAMPLE__", csv_text)
    if HOSTED:
        html = html.replace("<body>", "<body><div style=\"background:#fff4d6;border-bottom:1px solid #e0c36a;padding:6px 14px;font:13px sans-serif;color:#4a3b00\">"
                            "<b>Hosted demo.</b> All statistics here are computed live in your browser from the data (including any CSV you upload; uploads never leave your browser). "
                            "Live AI analysis is not available in this hosted version. <a href=\"/demo\">Testing guide &amp; sample files</a></div>", 1)
    return Response(html, mimetype="text/html")


@app.get("/opportunities")
def opportunities_page():
    return send_from_directory(HERE / "static", "opportunities.html")


@app.get("/opportunities/v1")
def opportunities_page_v1():
    return send_from_directory(HERE / "static", "opportunities_v1.html")


@app.get("/api/opportunities")
def opportunities_data():
    """?version=v1 -> the preserved original data; default -> v2 (falls back to v1 if v2 has not been generated)."""
    v2, v1 = HERE / "results" / "opportunities_v2.json", HERE / "results" / "opportunities.json"
    p = v1 if (request.args.get("version") == "v1" or not v2.exists()) else v2
    if not p.exists():
        return jsonify(error="not generated"), 404
    return Response(p.read_text(), mimetype="application/json")


@app.get("/audit")
def audit_page():
    return send_from_directory(HERE / "static", "audit.html")


@app.get("/api/status")
def status():
    mock = os.environ.get("REVIEWIQ_MOCK") == "1" and not HOSTED
    return jsonify(hosted=HOSTED, api_key_set=bool(os.environ.get("ANTHROPIC_API_KEY")) and not HOSTED, mock_mode=mock, model=ai_audit.DEFAULT_MODEL,
                   dataset=dict(name=DS["name"], rows=len(DS["data"]), rows_with_text=sum(1 for d in DS["data"] if d["text"]), dq=DS["dq"]),
                   rules_override=_override(), has_results=(HERE / "out" / "results.json").exists() or (HERE / "results" / "agent_results.json").exists())


@app.post("/api/dataset")
def upload_dataset():
    f = request.files.get("file")
    if not f:
        return jsonify(error="no file"), 400
    text = f.read().decode("utf-8", errors="replace")
    if HOSTED:   # validate only: never replace the shared server dataset in a public deployment
        try:
            data, dq = core.load_csv_text(text)
        except core.DatasetError as e:
            return jsonify(error=str(e)), 400
        return jsonify(ok=True, rows=len(data), dq=dq, note=f"File is valid: {len(data)} reviews parsed. In the hosted demo it is only validated, not stored; analyze it on the main dashboard (uploaded there, it is processed in your browser).")
    try:
        load_dataset(text, f.filename)
    except core.DatasetError as e:
        return jsonify(error=str(e)), 400
    return jsonify(ok=True, rows=len(DS["data"]), dq=DS["dq"])


@app.post("/api/run")
def run():
    if HOSTED:
        return jsonify(error=HOSTED_NO_AI_MSG), 403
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
    cur = json.loads(json.dumps(_override()))
    for kind in ("add", "remove"):
        for cat, kws in (body.get(kind) or {}).items():
            if cat not in base:
                return jsonify(error=f"unknown category {cat}"), 400
            cur.setdefault(kind, {}).setdefault(cat, [])
            cur[kind][cat] = sorted(set(cur[kind][cat]) | {str(k).lower().strip() for k in kws if str(k).strip()})
    if HOSTED:
        if len(_SESS_OVERRIDES) > 500:
            _SESS_OVERRIDES.clear()
        _SESS_OVERRIDES[_sid()] = cur
        return jsonify(ok=True, override=cur)
    OVERRIDE.parent.mkdir(exist_ok=True)
    OVERRIDE.write_text(json.dumps(cur, indent=1))
    return jsonify(ok=True, override=cur)


@app.post("/api/reset_rules")
def reset_rules():
    if HOSTED:
        _SESS_OVERRIDES.pop(request.cookies.get("riq_sid", ""), None)
        return jsonify(ok=True)
    if OVERRIDE.exists():
        OVERRIDE.unlink()
    return jsonify(ok=True)


# ---------------------------------------------------------------- Human Validation (blinded labeling + evaluation)
VSTORE = validation.Store(Path(os.environ.get("REVIEWIQ_VALIDATION_DIR", validation.VAL_DIR)))   # env override is for tests only
BLIND_KEYS = ("id", "order", "cls", "title", "text")   # whitelist: nothing else ever reaches the browser before lock


@app.get("/validate")
def validate_page():
    return send_from_directory(HERE / "static", "validate.html")


@app.get("/api/validate/state")
def validate_state():
    if not VSTORE.exists():
        return jsonify(error="validation set not built; run: python scripts/build_validation_set.py"), 404
    st = VSTORE.state()
    items = [{**{k: i[k] for k in BLIND_KEYS}, "answer": st["answers"].get(str(i["id"]))} for i in VSTORE.items()]
    return jsonify(items=items, categories=validation.CATEGORIES, locked=st["locked"], locked_at=st["locked_at"],
                   answered=len(st["answers"]), total=len(items), set_hash=st["set_hash"], hosted_readonly=HOSTED)


@app.post("/api/validate/answer")
def validate_answer():
    if HOSTED:
        return jsonify(error=HOSTED_READONLY_MSG), 403
    b = request.get_json(force=True)
    try:
        if b.get("label") in (None, ""):
            st = VSTORE.clear(int(b["id"]))
        else:
            st = VSTORE.answer(int(b["id"]), b["label"], b.get("note", ""))
    except validation.Locked as e:
        return jsonify(error=str(e)), 409
    except (ValueError, KeyError, TypeError) as e:
        return jsonify(error=str(e)), 400
    return jsonify(ok=True, answered=len(st["answers"]))


@app.post("/api/validate/lock")
def validate_lock():
    if HOSTED:
        return jsonify(error=HOSTED_READONLY_MSG), 403
    try:
        st = VSTORE.lock()
    except ValueError as e:
        return jsonify(error=str(e)), 400
    return jsonify(ok=True, locked_at=st["locked_at"])


@app.get("/api/validate/report")
def validate_report():
    try:
        return jsonify(VSTORE.report())
    except validation.Locked as e:
        return jsonify(error=str(e)), 403


@app.get("/api/validate/export/<name>")
def validate_export(name):
    try:
        if name == "human_labels.csv" and not VSTORE.state()["locked"]:
            text = VSTORE.human_labels_csv()          # human-only, safe before lock
        else:
            files = validation.exports(VSTORE.report(), VSTORE.pairs(), VSTORE.state())
            if name not in files:
                return jsonify(error="unknown export"), 404
            text = files[name]
    except validation.Locked as e:
        return jsonify(error=str(e)), 403
    return Response(text, mimetype="text/csv", headers={"Content-Disposition": f"attachment; filename={name}"})


# ---- additional blinded sets (diagnostic re-label, fresh v2 validation). Same rules as the main set: no AI info before lock.
_SETS_BASE = Path(os.environ.get("REVIEWIQ_SETS_DIR", HERE / "results"))   # env override is for tests only
SET_DIRS = {"rediag": _SETS_BASE / "validation_rediag", "fresh": _SETS_BASE / "validation_fresh"}
SET_STORES: dict = {}


def _set(name):
    if name not in SET_DIRS:
        return None
    if name not in SET_STORES:
        SET_STORES[name] = validation_sets.SetStore(SET_DIRS[name])
    return SET_STORES[name]


@app.get("/api/validate/<setname>/state")
def vset_state(setname):
    st_ = _set(setname)
    if st_ is None or not st_.exists():
        return jsonify(error="this validation set has not been built yet"), 404
    st, sc = st_.state(), st_.schema()
    items = [{**{k: i[k] for k in BLIND_KEYS}, "answer": st["answers"].get(str(i["id"]))} for i in st_.items()]
    return jsonify(items=items, schema=sc, locked=st["locked"], locked_at=st["locked_at"], answered=len(st["answers"]), total=len(items), hosted_readonly=HOSTED)


@app.post("/api/validate/<setname>/answer")
def vset_answer(setname):
    if HOSTED:
        return jsonify(error=HOSTED_READONLY_MSG), 403
    st_ = _set(setname)
    if st_ is None or not st_.exists():
        return jsonify(error="unknown set"), 404
    b = request.get_json(force=True)
    try:
        st = st_.clear(int(b["id"])) if b.get("label") in (None, "") else st_.answer(int(b["id"]), b["label"], b.get("secondary"), b.get("note", ""))
    except validation.Locked as e:
        return jsonify(error=str(e)), 409
    except (ValueError, KeyError, TypeError) as e:
        return jsonify(error=str(e)), 400
    return jsonify(ok=True, answered=len(st["answers"]))


@app.post("/api/validate/<setname>/lock")
def vset_lock(setname):
    if HOSTED:
        return jsonify(error=HOSTED_READONLY_MSG), 403
    st_ = _set(setname)
    if st_ is None or not st_.exists():
        return jsonify(error="unknown set"), 404
    try:
        st = st_.lock()
    except ValueError as e:
        return jsonify(error=str(e)), 400
    return jsonify(ok=True, locked_at=st["locked_at"])


@app.get("/api/validate/<setname>/report")
def vset_report(setname):
    st_ = _set(setname)
    if st_ is None or not st_.exists():
        return jsonify(error="unknown set"), 404
    try:
        return jsonify(st_.report())
    except validation.Locked as e:
        return jsonify(error=str(e)), 403


@app.get("/api/validate/<setname>/export/<name>")
def vset_export(setname, name):
    st_ = _set(setname)
    if st_ is None or not st_.exists():
        return jsonify(error="unknown set"), 404
    try:
        text = st_.human_labels_csv() if (name == "human_labels.csv" and not st_.state()["locked"]) else st_.exports().get(name)
    except validation.Locked as e:
        return jsonify(error=str(e)), 403
    if text is None:
        return jsonify(error="unknown export"), 404
    return Response(text, mimetype="text/csv", headers={"Content-Disposition": f"attachment; filename={name}"})


def create():
    p = HERE / "data" / "reviews.csv"
    if p.exists():
        load_dataset(p.read_text(encoding="utf-8", errors="replace"), p.name)
    return app


if __name__ == "__main__":
    create()
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5055)), debug=False)
