"""Build the FRESH validation set (v2 instructions). Two phases so the order of events is verifiable:
  --phase sample : draws 100 reviews (seed 20261208) from dissatisfied reviews OUTSIDE the 1,000-review development pool, plus 10 repeats;
                   writes sample_ids.json, blind items.json, schema.json and agent input chunks (to --chunks DIR).
  --phase key    : after Claude (frozen v2 instructions) has labeled the chunks, ingests/validates the labels and writes the sealed key.json.
Both phases refuse to run if the frozen protocol files have uncommitted changes, and record the commit that froze them.
Usage: python scripts/build_fresh_validation_set.py --phase sample --chunks DIR
       python scripts/build_fresh_validation_set.py --phase key --labels DIR"""
import argparse, hashlib, json, random, subprocess, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
import core, validation as V, rootcause_v2 as R

SEED, N, N_REPEAT, MIN_GAP = 20261208, 100, 10, 30
OUT = V.HERE / "results" / "validation_fresh"
FROZEN = ["docs/FRESH_VALIDATION_PROTOCOL.md", "results/validation_fresh/criteria.json", "rootcause_v2.py",
          "results/prompts/rootcause_v2_instructions.txt", "results/prompts/agent_wrapper_prompt.txt"]
ap = argparse.ArgumentParser(); ap.add_argument("--phase", required=True, choices=["sample", "key"])
ap.add_argument("--chunks"); ap.add_argument("--labels"); a = ap.parse_args()

def git(*c):
    return subprocess.run(["git", *c], cwd=V.HERE, capture_output=True, text=True, check=True).stdout.strip()
if git("status", "--porcelain", "--", *FROZEN):
    sys.exit("frozen protocol files have uncommitted changes; commit the protocol first")
protocol_commit = git("log", "-1", "--format=%H", "--", *FROZEN)

data, _ = core.load_csv_file(core.HERE / "data" / "reviews.csv")
dis = sorted((d for d in data if d["text"] and (d["rec"] == 0 or d["rating"] <= 2)), key=lambda d: d["id"])
pool = {r["review_id"] for r in json.loads((V.HERE / "results" / "labels" / "ai_root_cause_labels.json").read_text())}
excluded = pool | {i["id"] for i in json.loads(V.Store().items_f.read_text())}
population = [d for d in dis if d["id"] not in excluded]
rng = random.Random(SEED)
sample = rng.sample(population, N)
byid = {d["id"]: d for d in sample}

def build_order():
    r2 = random.Random(SEED + 1)
    base = [d["id"] for d in sample]; r2.shuffle(base)
    reps = r2.sample(base[:N - MIN_GAP], N_REPEAT)   # only items early enough to be repeated >= MIN_GAP positions later
    seq = [(i, None) for i in base]
    for n_, rid in enumerate(reps):
        pos = next(k for k, (i, rp) in enumerate(seq) if i == rid and rp is None)
        ins = r2.randint(min(pos + MIN_GAP, len(seq)), len(seq))
        seq.insert(ins, (900001 + n_, rid))
    return seq, reps

if a.phase == "sample":
    if (OUT / "key.json").exists():
        sys.exit("key.json already exists; the sample is already labeled")
    assert not (set(byid) & excluded) and len(population) == len(dis) - len(excluded & {d["id"] for d in dis})
    seq, reps = build_order()
    items = []
    for n_, (iid, rep) in enumerate(seq, 1):
        d = byid[rep or iid]
        items.append({"id": iid, "order": n_, "cls": d["cls"], "title": d["title"], "text": d["text"]})
    cats = [{"key": R.NONE, "label": R.DETAILS[R.NONE]["label"], "definition": R.DETAILS[R.NONE]["def"], "family": None}]
    for f, ds in R.FAMILIES.items():
        for k in ds:
            cats.append({"key": k, "label": R.DETAILS[k]["label"], "definition": R.DETAILS[k]["def"], "family": f})
    schema = {"kind": "fresh", "title": "Fresh validation (v2)", "none_key": R.NONE, "allow_secondary": True,
              "family_order": R.FAMILY_ORDER, "categories": cats, "guide": R.GUIDE, "boundaries": R.BOUNDARIES,
              "intro": "Label from the words only. No star rating, recommend flag or Claude label is shown. Follow the rules below; some reviews appear twice on purpose."}
    OUT.mkdir(exist_ok=True)
    (OUT / "sample_ids.json").write_text(json.dumps({"seed": SEED, "n": N, "population_size": len(population), "excluded_pool_size": len(excluded),
        "protocol_commit": protocol_commit, "review_ids": sorted(byid), "repeat_of": {str(900001 + i): r for i, r in enumerate(reps)}}, indent=1))
    (OUT / "items.json").write_text(json.dumps(items, ensure_ascii=False, indent=1))
    (OUT / "schema.json").write_text(json.dumps(schema, indent=1))
    chunks = Path(a.chunks); chunks.mkdir(parents=True, exist_ok=True)
    ids = sorted(byid)
    for k in range(0, N, 50):
        (chunks / f"chunk_{k // 50:02d}.json").write_text(json.dumps(
            [{"review_id": i, "class": byid[i]["cls"], "title": byid[i]["title"], "text": byid[i]["text"]} for i in ids[k:k + 50]], ensure_ascii=False))
    print(f"population {len(population)} (excluded {len(excluded)}); sampled {N}; {len(items)} items incl. {N_REPEAT} repeats; protocol commit {protocol_commit[:10]}")
else:
    ids_f = json.loads((OUT / "sample_ids.json").read_text())
    assert ids_f["protocol_commit"] == protocol_commit, "frozen files changed since the sample was drawn"
    lab = {}
    for f in sorted(Path(a.labels).glob("chunk_*.json")):
        for x in json.loads(f.read_text()):
            x["review_id"] = int(x["review_id"]); lab[x["review_id"]] = x
    assert set(lab) == set(ids_f["review_ids"]), "labels do not cover exactly the sample"
    probs = {i: R.validate(x, byid[i]["text"], byid[i]["title"]) for i, x in lab.items()}
    probs = {i: p for i, p in probs.items() if p}
    if probs:
        sys.exit(f"invalid labels (not auto-fixed): {probs}")
    rep_of = {int(k): v for k, v in ids_f["repeat_of"].items()}
    items = []
    for it in json.loads((OUT / "items.json").read_text()):
        src = rep_of.get(it["id"], it["id"]); x = lab[src]
        items.append({"id": it["id"], "ai_primary": x["primary_issue"], "ai_secondary": x["secondary_issue"], "ai_confidence": x["confidence"],
                      "ai_states_complaint": x["states_complaint"], "ai_specific_problem": x["specific_problem"], "repeat_of": rep_of.get(it["id"])})
    h = lambda p: hashlib.sha256((V.HERE / p).read_bytes()).hexdigest()
    meta = {"kind": "fresh", "seed": SEED, "n": N, "n_repeats": N_REPEAT, "protocol_commit": protocol_commit,
            "criteria": json.loads((OUT / "criteria.json").read_text()), "instructions_sha256": h("results/prompts/rootcause_v2_instructions.txt"),
            "labeler": "Claude Code subagents (sonnet), frozen v2 instructions, no star rating shown",
            "population_size": ids_f["population_size"], "excluded_development_pool": ids_f["excluded_pool_size"]}
    (OUT / "key.json").write_text(json.dumps({"meta": meta, "items": items}, ensure_ascii=False, indent=1))
    (OUT / "ai_labels_fresh_v2.json").write_text(json.dumps([lab[i] for i in sorted(lab)], ensure_ascii=False, indent=0))
    print("key written;", len(items), "items; sealed until you lock")
