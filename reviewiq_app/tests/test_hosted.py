"""Hosted-demo mode tests. Run: python tests/test_hosted.py (or pytest).  Runs the app in a SUBPROCESS with REVIEWIQ_HOSTED=1
so the module-level flag is set cleanly. Verifies: no live AI, read-only evidence, per-visitor rules, upload is validate-only,
and that the committed validation evidence files are not modified by any request."""
import hashlib, json, os, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).parent.parent
PROG = r'''
import os, json, sys
sys.path.insert(0, %r)
from wsgi import app
c = app.test_client(); out = {}
out["health"] = c.get("/healthz").get_json()
out["status"] = c.get("/api/status").get_json()
out["run"] = c.post("/api/run", json={"n": 100}).status_code
out["answer_main"] = c.post("/api/validate/answer", json={"id": 1, "label": "none_unclear"}).status_code
out["answer_rediag"] = c.post("/api/validate/rediag/answer", json={"id": 1, "label": "x"}).status_code
out["lock_rediag"] = c.post("/api/validate/rediag/lock").status_code
out["lock_fresh"] = c.post("/api/validate/fresh/lock").status_code
out["fresh_report"] = c.get("/api/validate/fresh/report").status_code
out["main_report"] = c.get("/api/validate/report").status_code
out["rediag_report"] = c.get("/api/validate/rediag/report").status_code
import io
good = open(%r, "rb").read(); bad = open(%r, "rb").read()
r = c.post("/api/dataset", data={"file": (io.BytesIO(good), "g.csv")}, content_type="multipart/form-data"); out["upload_good"] = [r.status_code, r.get_json().get("rows")]
r = c.post("/api/dataset", data={"file": (io.BytesIO(bad), "b.csv")}, content_type="multipart/form-data"); out["upload_bad"] = r.status_code
out["server_rows_after_upload"] = c.get("/healthz").get_json()["rows"]
a, b = app.test_client(), app.test_client()
a.post("/api/apply_rules", json={"add": {"Sizing & fit": ["zzmarker"]}})
out["rules_mine"] = "zzmarker" in a.get("/api/status").get_data(as_text=True)
out["rules_other"] = "zzmarker" in b.get("/api/status").get_data(as_text=True)
out["samples"] = [c.get("/samples/" + n).status_code for n in ("sample_real_reviews_200.csv", "sample_minimal_columns_20.csv", "invalid_missing_columns.csv", "../app.py")]
out["pages"] = [c.get(u).status_code for u in ("/", "/audit", "/opportunities", "/opportunities/v1", "/validate", "/demo", "/api/opportunities", "/api/results")]
print("JSON:" + json.dumps(out))
'''
EVID = ["results/validation/human_state.json", "results/validation_fresh/human_state.json", "results/validation_fresh/key.json", "results/validation_rediag/items.json"]
def sha(p): return hashlib.sha256((ROOT / p).read_bytes()).hexdigest()

def test_hosted_mode():
    before = {p: sha(p) for p in EVID}
    had_state = (ROOT / "results/validation_rediag/human_state.json").exists()
    env = {**os.environ, "REVIEWIQ_HOSTED": "1"}; env.pop("REVIEWIQ_MOCK", None); env.pop("ANTHROPIC_API_KEY", None)
    prog = PROG % (str(ROOT), str(ROOT / "samples/sample_minimal_columns_20.csv"), str(ROOT / "samples/invalid_missing_columns.csv"))
    r = subprocess.run([sys.executable, "-c", prog], capture_output=True, text=True, env=env, timeout=180)
    assert r.returncode == 0, r.stderr[-800:]
    o = json.loads([l for l in r.stdout.splitlines() if l.startswith("JSON:")][0][5:])
    assert o["health"]["hosted"] is True and o["health"]["rows"] == 23486
    assert o["status"]["hosted"] is True and o["status"]["api_key_set"] is False and o["status"]["mock_mode"] is False
    assert o["run"] == 403                                    # no live AI
    assert o["answer_main"] == o["answer_rediag"] == o["lock_rediag"] == o["lock_fresh"] == 403   # evidence read-only
    assert o["fresh_report"] == 200 and o["main_report"] == 200   # locked results are viewable
    assert o["rediag_report"] == 403                           # never completed; stays gated
    assert o["upload_good"] == [200, 20] and o["upload_bad"] == 400
    assert o["server_rows_after_upload"] == 23486              # an upload never replaces the shared dataset
    assert o["rules_mine"] is True and o["rules_other"] is False
    assert o["samples"] == [200, 200, 200, 404]
    assert all(c == 200 for c in o["pages"]), o["pages"]
    assert {p: sha(p) for p in EVID} == before                  # evidence untouched
    assert (ROOT / "results/validation_rediag/human_state.json").exists() == had_state   # no human_state created by a visitor

def test_no_secrets_in_repo_files():
    for f in ["app.py", "wsgi.py", "render.yaml", "../render.yaml", "../Dockerfile", "gunicorn.conf.py", "static/demo.html"]:
        p = ROOT / f
        if p.exists():
            t = p.read_text()
            assert "sk-ant-" not in t and "ANTHROPIC_API_KEY=" not in t.replace("ANTHROPIC_API_KEY=...", "")

if __name__ == "__main__":
    test_hosted_mode(); test_no_secrets_in_repo_files(); print("hosted tests OK")
