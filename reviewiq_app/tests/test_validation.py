"""Tests for the Human Validation module. Run: python tests/test_validation.py  (or pytest).
All 'human answers' in these tests are synthetic fixtures written to a TEMP directory to exercise the code.
They never touch results/validation/ and are never used as validation results."""
import json, os, random, sys, tempfile, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
os.environ["REVIEWIQ_MOCK"] = "1"
import rootcause, validation as V

def fake_pool(n=1000, seed=1):
    rng = random.Random(seed)
    w = [30, 25, 20, 40, 150, 60, 50, 60, 70, 40, 130, 25, 5]          # skewed, one tiny category
    keys = list(rootcause.ISSUES)
    reviews, labels = {}, {}
    for i in range(1, n + 1):
        k = rng.choices(keys, w)[0]
        reviews[i] = {"id": i, "cls": "Dresses", "title": f"t{i}", "text": f"text {i}", "rating": 1, "rec": 0}
        labels[i] = {"review_id": i, "primary_issue": k, "secondary_issue": None, "specific_problem": "x", "text_supports": rng.random() > .05}
    return reviews, labels

def test_sampling_reproducible_and_covers_categories():
    rv, lb = fake_pool()
    a, ka = V.build_set(rv, lb); b, kb = V.build_set(rv, lb)
    assert [i["id"] for i in a] == [i["id"] for i in b] and len(a) == 100 and len({i["id"] for i in a}) == 100
    c, _ = V.build_set(rv, lb, seed=1)
    assert [i["id"] for i in a] != [i["id"] for i in c]
    pool, alloc = ka["meta"]["pool_by_category"], ka["meta"]["allocation"]
    assert all(alloc[k] >= min(V.FLOOR_PER_CATEGORY, pool[k]) for k in pool)      # coverage floor
    assert sum(alloc.values()) == 100
    # weights recover the pool size
    assert abs(sum(k["weight"] for k in ka["items"]) - ka["meta"]["pool_size"]) < 1e-6
    # presentation order is shuffled, not grouped by category
    cats = [k["ai_category"] for k in ka["items"]]
    assert sum(cats[i] != cats[i + 1] for i in range(99)) > 60

def test_blind_items_contain_no_labels_or_ratings():
    rv, lb = fake_pool()
    items, _ = V.build_set(rv, lb)
    assert all(set(i) == {"id", "order", "cls", "title", "text"} for i in items)

def test_metrics_hand_checked():
    # 2x2 example: po=.7, pe=.5 -> kappa=.4 ; class A: tp=20, ai_n=30, human_n=25
    rows = [{"human": h, "ai_category": a, "weight": 1.0, "note": "", "id": i, "cls": "", "title": "", "text": "",
             "ai_secondary": None, "ai_specific_problem": ""} for i, (h, a) in enumerate(
        [("price_value", "price_value")] * 20 + [("price_value", "other")] * 5 + [("other", "price_value")] * 10 + [("other", "other")] * 15)]
    r = V.evaluate(rows)
    assert r["agreement"] == 0.7 and r["kappa"] == 0.4 and r["n_disagreements"] == 15
    pa = {p["issue"]: p for p in r["per_issue"]}["price_value"]
    assert (pa["human_n"], pa["ai_n"], pa["matches"]) == (25, 30, 20)
    assert pa["precision"] == round(20 / 30, 4) and pa["recall"] == 0.8
    assert abs(pa["f1"] - 2 * (20/30) * .8 / ((20/30) + .8)) < 1e-3
    assert r["top_confusions"][0] == {"human": "other", "ai": "price_value", "n": 10}
    assert V.kappa([("a", "a"), ("a", "a")]) is None                  # undefined when chance agreement is 1

def make_client(tmp):
    import app as A
    rv, lb = fake_pool(); items, key = V.build_set(rv, lb)
    st = V.Store(Path(tmp)); st.dir.mkdir(parents=True, exist_ok=True)
    st.items_f.write_text(json.dumps(items)); st.key_f.write_text(json.dumps(key))
    A.VSTORE = st
    return A.app.test_client(), st, items, key

def test_blinding_and_lock_flow_via_http():
    real = V.VAL_DIR / "human_state.json"
    before = real.exists()
    with tempfile.TemporaryDirectory() as tmp:
        c, st, items, key = make_client(tmp)
        s = c.get("/api/validate/state"); assert s.status_code == 200
        raw = s.get_data(as_text=True)
        for bad in ("primary_issue", "ai_category", "ai_primary", "rating", "weight", "specific_problem", "secondary"):
            assert bad not in raw, bad
        assert set(s.json["items"][0]) == {"id", "order", "cls", "title", "text", "answer"}
        assert len(s.json["categories"]) == 14 and "none_unclear" in s.json["categories"]
        # nothing revealed before lock
        assert c.get("/api/validate/report").status_code == 403
        assert c.get("/api/validate/export/evaluation_summary.csv").status_code == 403
        assert c.get("/api/validate/export/paired_labels.csv").status_code == 403
        assert c.post("/api/validate/answer", json={"id": items[0]["id"], "label": "bogus"}).status_code == 400
        assert c.post("/api/validate/answer", json={"id": 999999, "label": "other"}).status_code == 400
        # answer 99 of 100 (test fixture labels) -> cannot lock yet
        fixture = random.Random(3)
        for it in items[:99]:
            assert c.post("/api/validate/answer", json={"id": it["id"], "label": fixture.choice(list(V.CATEGORIES))}).status_code == 200
        assert c.post("/api/validate/lock").status_code == 400
        assert c.get("/api/validate/export/human_labels.csv").status_code == 200       # human-only export is fine
        # revise an answer, then clear it, then answer again (editing before lock)
        i0 = items[0]["id"]
        c.post("/api/validate/answer", json={"id": i0, "label": "other", "note": "n"})
        assert c.get("/api/validate/state").json["items"][0]["answer"]["label"] == "other"
        c.post("/api/validate/answer", json={"id": i0, "label": ""})
        assert c.get("/api/validate/state").json["answered"] == 98
        c.post("/api/validate/answer", json={"id": i0, "label": "price_value"})
        c.post("/api/validate/answer", json={"id": items[99]["id"], "label": "none_unclear"})
        assert c.post("/api/validate/lock").status_code == 200
        # locked: edits rejected, report available and consistent with the stored labels
        assert c.post("/api/validate/answer", json={"id": i0, "label": "other"}).status_code == 409
        rep = c.get("/api/validate/report").json
        ans = json.loads(st.state_f.read_text())["answers"]
        kk = {k["id"]: k["ai_category"] for k in key["items"]}
        exp = sum(ans[str(i)]["label"] == kk[i] for i in kk) / 100
        assert rep["n"] == 100 and rep["agreement"] == round(exp, 4)
        assert sum(sum(r.values()) for r in rep["confusion"].values()) == 100
        assert rep["sampling"]["seed"] == V.SEED
        for name in ("evaluation_summary.csv", "evaluation_by_issue.csv", "confusion_matrix.csv", "disagreements.csv", "paired_labels.csv", "human_labels.csv"):
            r = c.get("/api/validate/export/" + name); assert r.status_code == 200 and r.data.count(b"\n") >= 2, name
            assert (st.export_dir / name).exists()
        assert c.get("/api/validate/export/nope.csv").status_code == 404
    assert real.exists() == before                      # tests never touch the real human labels

def test_existing_pages_still_served():
    import app as A
    A.create(); c = A.app.test_client()
    for p in ("/", "/audit", "/opportunities", "/validate", "/api/opportunities", "/api/results"):
        assert c.get(p).status_code == 200, p

if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            t = time.time(); f(); print("ok", k, round(time.time() - t, 1), "s")
