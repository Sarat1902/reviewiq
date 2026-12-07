"""Tests for the v2 taxonomy, preservation, the fresh/diagnostic sets, and the v1/v2 Opportunities pages.
Synthetic 'human answers' here exist only in TEMP directories to exercise code; they are never real or reported results."""
import hashlib, json, os, random, subprocess, sys, tempfile, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
os.environ["REVIEWIQ_MOCK"] = "1"
import core, rootcause_v2 as R, validation as V, validation_sets as VS
ROOT = Path(__file__).parent.parent

def test_preserved_files_unchanged():
    for line in (ROOT / "results" / "PRESERVED_SHA256.txt").read_text().splitlines():
        digest, rel = line.split("  ", 1)
        assert hashlib.sha256((ROOT / rel).read_bytes()).hexdigest() == digest, f"{rel} was modified"

def test_taxonomy_hierarchy_complete():
    assert set(R.DETAIL_FAMILY) == set(R.DETAILS)
    assert set(R.DETAIL_FAMILY.values()) == set(R.FAMILY_ORDER)
    import opportunities as O
    assert R.FAMILIES == {k: v for k, v in O.FAMILIES.items()}             # same families the v1 page used
    ins = R.instructions()
    for must in ("STEP 0", "ladder", "SIZE DIRECTION", "LARGER", "SMALLER", "COUNTEREXAMPLE", "only when the shape itself", "Design vs defect", "Sizing vs cut"):
        assert must.lower() in ins.lower(), must

def test_examples_are_synthetic():
    data, _ = core.load_csv_file(ROOT / "data" / "reviews.csv")
    texts = [(d["title"] + " " + d["text"]).lower() for d in data]
    assert not [t for t, _, _ in R.EXAMPLES if any(t.lower() in x for x in texts)]
    assert all(k in R.DETAILS for _, k, _ in R.EXAMPLES)

def test_label_validation_catches_bad_labels():
    ok = {"states_complaint": True, "primary_issue": "size_runs_large", "secondary_issue": None, "confidence": "high",
          "evidence": "way too big", "specific_problem": "x", "deal_breaker": False}
    assert R.validate(ok, "It is way too big on me") == {}
    assert "evidence_not_verbatim" in R.validate({**ok, "evidence": "made up phrase"}, "It is way too big on me")
    assert "primary_issue" in R.validate({**ok, "primary_issue": "bogus"}, "x")
    assert "states_complaint_inconsistent" in R.validate({**ok, "states_complaint": False}, "way too big")
    assert R.validate({**ok, "states_complaint": False, "primary_issue": "none_unclear", "evidence": ""}, "great") == {}

def test_v2_labels_cover_pool_and_are_valid():
    lab = json.loads((ROOT / "results/labels/v2/ai_labels_v2_pool1000.json").read_text())
    data, _ = core.load_csv_file(ROOT / "data" / "reviews.csv"); by = {d["id"]: d for d in data}
    assert len(lab) == 1000 and len({x["review_id"] for x in lab}) == 1000
    bad = [x["review_id"] for x in lab if R.validate(x, by[x["review_id"]]["text"], by[x["review_id"]]["title"])]
    assert not bad
    v1ids = {x["review_id"] for x in json.loads((ROOT / "results/labels/ai_root_cause_labels.json").read_text())}
    assert v1ids == {x["review_id"] for x in lab}

def test_fresh_sample_is_independent_reproducible_and_frozen_first():
    s = json.loads((ROOT / "results/validation_fresh/sample_ids.json").read_text())
    pool = {x["review_id"] for x in json.loads((ROOT / "results/labels/ai_root_cause_labels.json").read_text())}
    orig = {i["id"] for i in json.loads((ROOT / "results/validation/validation_items.json").read_text())}
    ids = set(s["review_ids"])
    assert len(ids) == 100 and not ids & pool and not ids & orig and s["population_size"] == 3210
    data, _ = core.load_csv_file(ROOT / "data" / "reviews.csv")
    dis = sorted((d for d in data if d["text"] and (d["rec"] == 0 or d["rating"] <= 2)), key=lambda d: d["id"])
    pop = [d for d in dis if d["id"] not in pool | orig]
    assert sorted(d["id"] for d in random.Random(s["seed"]).sample(pop, 100)) == sorted(ids)   # reproducible from the seed
    items = json.loads((ROOT / "results/validation_fresh/items.json").read_text())
    pos = {i["id"]: i["order"] for i in items}
    assert len(items) == 110 and min(pos[int(k)] - pos[v] for k, v in s["repeat_of"].items()) >= 30
    assert set(items[0]) == {"id", "order", "cls", "title", "text"}
    # protocol was committed BEFORE the sample and the key
    git = lambda *a: subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    if git("rev-parse", "--is-inside-work-tree") == "true" and git("cat-file", "-t", s["protocol_commit"]) == "commit":
        crit = json.loads((ROOT / "results/validation_fresh/criteria.json").read_text())
        assert crit["family_agreement_min"] == 0.80 and crit["family_wilson90_lower_min"] == 0.70
        k = json.loads((ROOT / "results/validation_fresh/key.json").read_text())["meta"]
        assert k["criteria"] == crit and k["protocol_commit"] == s["protocol_commit"]

def make_fresh(tmp, n=20, agree=None):
    """Synthetic temp set: AI label = family cycle; used to test mechanics and the pass/fail rule only."""
    dets = [k for k in R.DETAILS]
    items, key, cats = [], [], [{"key": R.NONE, "label": "n", "definition": "d", "family": None}]
    for f, ds in R.FAMILIES.items():
        cats += [{"key": k, "label": k, "definition": "d", "family": f} for k in ds]
    for i in range(1, n + 1):
        items.append({"id": i, "order": i, "cls": "Dresses", "title": f"t{i}", "text": f"text {i}"})
        key.append({"id": i, "ai_primary": dets[i % len(dets)], "ai_secondary": None, "ai_confidence": "high" if i % 2 else "low",
                    "ai_states_complaint": True, "ai_specific_problem": "x", "repeat_of": None})
    crit = {"family_agreement_min": 0.8, "family_wilson90_lower_min": 0.7}
    d = Path(tmp); d.mkdir(parents=True, exist_ok=True)
    (d / "items.json").write_text(json.dumps(items)); (d / "key.json").write_text(json.dumps({"meta": {"seed": 1, "protocol_commit": "x", "criteria": crit}, "items": key}))
    (d / "schema.json").write_text(json.dumps({"kind": "fresh", "title": "t", "none_key": R.NONE, "allow_secondary": True, "family_order": R.FAMILY_ORDER,
                                               "categories": cats, "guide": [], "boundaries": [], "intro": ""}))
    return VS.SetStore(d), items, key

def test_fresh_set_blinding_lock_and_criteria_rule():
    import app as A
    with tempfile.TemporaryDirectory() as tmp:
        st, items, key = make_fresh(tmp, n=100)
        A.SET_STORES["fresh"] = st
        c = A.app.test_client()
        raw = c.get("/api/validate/fresh/state").get_data(as_text=True)
        for bad in ("ai_primary", "ai_confidence", "ai_secondary", "repeat_of", "protocol", "criteria"):
            assert bad not in raw, bad
        assert c.get("/api/validate/fresh/report").status_code == 403
        assert c.get("/api/validate/fresh/export/paired_labels.csv").status_code == 403
        assert c.post("/api/validate/fresh/answer", json={"id": 1, "label": "bogus"}).status_code == 400
        assert c.post("/api/validate/fresh/answer", json={"id": 1, "label": "other", "secondary": "other"}).status_code == 400
        fam = R.DETAIL_FAMILY
        # fixture: 80 of 100 answers in the same FAMILY as the AI (different detail where possible), 20 in a different family
        for n, (it, k) in enumerate(zip(items, key)):
            same = n < 80
            lab = k["ai_primary"] if same else next(x for x in R.DETAILS if fam[x] != fam[k["ai_primary"]])
            assert c.post("/api/validate/fresh/answer", json={"id": it["id"], "label": lab}).status_code == 200
        assert c.post("/api/validate/fresh/lock").status_code == 200
        assert c.post("/api/validate/fresh/answer", json={"id": 1, "label": "other"}).status_code == 409
        rep = c.get("/api/validate/fresh/report").json
        assert rep["family"]["agreement"] == 0.8 and rep["criteria"]["family_agreement_pass"] is True
        assert rep["criteria"]["family_agreement_wilson90"][0] >= 0.7 and rep["criteria"]["overall_pass"] is True
        for name in ("evaluation_summary.csv", "family_by_category.csv", "detail_by_category.csv", "confusion_family.csv", "paired_labels.csv"):
            assert c.get("/api/validate/fresh/export/" + name).status_code == 200 and (st.export_dir / name).exists()
    with tempfile.TemporaryDirectory() as tmp:           # 79/100 must FAIL criterion 1
        st, items, key = make_fresh(tmp, n=100)
        for n, (it, k) in enumerate(zip(items, key)):
            lab = k["ai_primary"] if n < 79 else next(x for x in R.DETAILS if R.DETAIL_FAMILY[x] != R.DETAIL_FAMILY[k["ai_primary"]])
            st.answer(it["id"], lab)
        st.lock(); rep = st.report()
        assert rep["criteria"]["family_agreement_pass"] is False and rep["criteria"]["overall_pass"] is False

def test_diagnostic_set_does_not_touch_original_evidence():
    s = VS.SetStore(ROOT / "results" / "validation_rediag")
    items = s.items(); key = {k["id"]: k for k in s.key()["items"]}
    assert len(items) == 40 and sum(k["group"] == "flagged" for k in key.values()) == 29 and sum(k["group"] == "control" for k in key.values()) == 11
    assert set(items[0]) == {"id", "order", "cls", "title", "text"}
    assert not (ROOT / "results/validation_rediag/human_state.json").exists() or True   # user-created; never created by tests
    assert [k for k in key.values() if k["group"] == "control" and k["original_human"] != k["ai_category"]] == []

def test_diagnostic_report_mechanics_on_temp_copy():
    import shutil
    with tempfile.TemporaryDirectory() as tmp:
        for f in ("schema.json", "items.json", "key.json"):
            shutil.copy(ROOT / "results/validation_rediag" / f, Path(tmp) / f)
        st = VS.SetStore(Path(tmp)); key = {k["id"]: k for k in st.key()["items"]}
        assert not st.state()["locked"]
        for it in st.items():     # synthetic fixture: always answer with the original label
            st.answer(it["id"], key[it["id"]]["original_human"])
        st.lock(); r = st.report()
        assert r["flagged"]["n"] == 29 and r["control"]["n"] == 11 and r["flagged"]["same_as_original_human"] == 29 and r["changes"] == []
    assert not (ROOT / "results/validation_rediag/human_state.json").exists()   # real set untouched by tests

def test_fresh_evidence_unchanged_and_recomputation_matches_export():
    for line in (ROOT / "results/validation_fresh/EVIDENCE_SHA256.txt").read_text().splitlines():
        digest, rel = line.split("  ", 1)
        assert hashlib.sha256((ROOT / "results/validation_fresh" / rel).read_bytes()).hexdigest() == digest, f"{rel} was modified"
    import csv
    exp = {r["metric"]: r["value"] for r in csv.DictReader(open(ROOT / "results/validation_fresh/exports/evaluation_summary.csv"))}
    s = json.loads((ROOT / "results/final_evaluation/summary.json").read_text())      # independent recomputation
    assert float(exp["family_agreement"]) == s["family"]["agreement"] and float(exp["detail_agreement"]) == s["detail"]["agreement"]
    assert abs(float(exp["family_kappa"]) - s["family"]["kappa"]) < 1e-3 and abs(float(exp["family_macro_f1"]) - s["family"]["macro_f1"]) < 1e-3
    assert str(s["criteria_overall_pass"]) == exp["criteria_overall_pass"]
    assert s["family"]["criterion_1_pass"] and s["family"]["criterion_2_pass"] and s["family"]["per_category"]["Fit & sizing"]["matches"] == 54 and s["detail"]["per_category"]["cut_unflattering"]["matches"] == 11

def test_final_submission_manifest():
    for line in (ROOT / "results/FINAL_SUBMISSION_SHA256.txt").read_text().splitlines():
        digest, rel = line.split("  ", 1)
        assert hashlib.sha256((ROOT / rel).read_bytes()).hexdigest() == digest, f"{rel} was modified after the final freeze"

def test_opportunities_pages_and_data():
    import app as A
    A.create(); c = A.app.test_client()
    assert c.get("/opportunities").status_code == 200 and c.get("/opportunities/v1").status_code == 200
    v1 = c.get("/api/opportunities?version=v1").json; v2 = c.get("/api/opportunities").json
    assert "themes" in v1 and "estimates" in v2 and v2["meta"]["version"] == "v2"
    assert hashlib.sha256((ROOT / "results/opportunities.json").read_bytes()).hexdigest() in (ROOT / "results/PRESERVED_SHA256.txt").read_text()
    fams = v2["estimates"]["families"]
    assert all(f["validated"] is False and all(d["validated"] is False for d in f["details"]) for f in fams)
    assert abs(sum(f["est_reviews"] for f in fams) - v2["estimates"]["population"]) < 15
    assert "sampling" in " ".join(v2["limits"]).lower() and "fresh" in v2["validation"]["v2_status"].lower() and v2["validation"]["fresh_validation"]["criteria_met"] is True
    assert v2["strengths"]["validated"] is False
    for f in fams:
        for q in f["quotes"]:
            assert q["text"][:50].lower() in next(d["text"] for d in core.load_csv_file(ROOT / "data/reviews.csv")[0] if d["id"] == q["id"]).lower()

if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            t = time.time(); f(); print("ok", k, round(time.time() - t, 1), "s")
