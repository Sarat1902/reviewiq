"""Run: python -m pytest tests -q   (or python tests/test_all.py)"""
import json, os, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
os.environ["REVIEWIQ_MOCK"] = "1"
import core, ai_audit

FULL = Path(__file__).parent.parent / "data" / "reviews.csv"

def test_python_rules_match_dashboard_js_counts():
    data, dq = core.load_csv_file(FULL)
    assert len(data) == 23486 and dq["missing_text"] == 845
    core.annotate(data, core.load_rules(Path(core.HERE / "rules.json")))
    n = lambda c: sum(1 for d in data if c in d["rule_cats"])
    # numbers measured by the JavaScript dashboard on the same file
    assert (n("Sizing & fit"), n("Quality"), n("Comfort"), n("Price & value"), n(core.OTHER)) == (7125, 5526, 2807, 657, 714)

def test_sample_weights_recover_population():
    data, _ = core.load_csv_file(FULL)
    core.annotate(data, core.load_rules(Path(core.HERE / "rules.json")))
    s = core.stratified_sample(data, 1500)
    assert 1400 <= len(s) <= 1500
    with_text = sum(1 for d in data if d["text"])
    assert abs(sum(d["weight"] for d in s) - with_text) < 1

def _csv(hdr, *rows): return "\n".join([",".join(hdr)] + [",".join(r) for r in rows])

def test_robustness_variants():
    # renamed columns
    d, _ = core.load_csv_text(_csv(["Stars", "Review"], ["5", '"great, really"'], ["1", "bad"]))
    assert [x["rating"] for x in d] == [5, 1]
    # BOM + quoted newline + escaped quote
    d, _ = core.load_csv_text('﻿Rating,Review Text\n3,"line1\nline2 ""q"""\n')
    assert d[0]["text"] == 'line1\nline2 "q"'
    # invalid / missing ratings are excluded and counted
    d, dq = core.load_csv_text(_csv(["Rating", "Review Text"], ["9", "x"], ["", "y"], ["4", "ok"]))
    assert len(d) == 1 and dq["bad_rating"] == 2
    # missing optional columns -> defaults
    d, _ = core.load_csv_text(_csv(["rating", "text"], ["2", "too small"]))
    assert d[0]["dept"] == "(missing)"
    # missing required column -> clear error
    for bad in (_csv(["Rating", "Foo"], ["1", "x"]), _csv(["Foo", "Review Text"], ["1", "x"]), "Rating,Review Text\n"):
        try: core.load_csv_text(bad); assert False
        except core.DatasetError as e: assert str(e)
    # ragged row is counted, not fatal
    d, dq = core.load_csv_text("Rating,Review Text,Age\n5,fine\n4,ok,30\n")
    assert dq["bad_width"] == 1 and len(d) == 2

def test_mock_pipeline_end_to_end():
    data, _ = core.load_csv_file(FULL)
    rules = core.load_rules(Path(core.HERE / "rules.json"))
    ai_audit.run_audit(data, rules, 200, "mock", True)
    assert ai_audit.STATE["status"] == "done", ai_audit.STATE
    res = json.loads((core.HERE / "out" / "results.json").read_text())
    assert res["meta"]["mock"] and res["meta"]["sample_labeled"] > 150
    assert {r["category"] for r in res["rule_accuracy"]} == set(rules)
    assert res["rating_vs_text_sentiment"]

def test_evidence_validation():
    d = dict(title="", text="Runs way too small on me")
    v = ai_audit.validate_label({"text_sentiment": "negative", "complaints": [
        {"category": "sizing_fit", "evidence": "too small"}, {"category": "quality", "evidence": "falls apart"}]}, d)
    assert [c["verified"] for c in v["complaints"]] == [True, False]

def test_flask_endpoints():
    import app as A
    A.create(); c = A.app.test_client()
    assert c.get("/api/status").json["dataset"]["rows"] == 23486
    html = c.get("/").get_data(as_text=True)
    assert "Women" not in html[:0] and "Clothing ID" in html and "__SAMPLE__" not in html and "__OVERRIDE__" not in html
    assert c.post("/api/dataset", data={"file": (__import__("io").BytesIO(b"Foo,Bar\n1,2"), "x.csv")}).status_code == 400
    assert c.post("/api/apply_rules", json={"add": {"Nope": ["x"]}}).status_code == 400
    r = c.post("/api/apply_rules", json={"add": {"Quality": ["Zipper broke"]}, "remove": {"Comfort": ["heavy"]}})
    assert r.status_code == 200
    assert "zipper broke" in core.load_rules()["Quality"] and "heavy" not in core.load_rules()["Comfort"]
    c.post("/api/reset_rules")
    assert "heavy" in core.load_rules()["Comfort"]

if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            t = time.time(); f(); print("ok", k, round(time.time() - t, 1), "s")
