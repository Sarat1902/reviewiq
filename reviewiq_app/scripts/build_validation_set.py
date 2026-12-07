"""Build the 100-review blinded validation set from the committed Claude labels.

Usage:  python scripts/build_validation_set.py [--seed 20261107] [--n 100] [--force]

Writes (in results/validation/):
  validation_items.json   BLIND items served to the labeling UI (id, department, title, text only)
  validation_ai_key.json  Claude's labels for those items - the server will not read it for the browser until you lock
Refuses to overwrite once you have started labeling (human_state.json exists) unless --force.
"""
import argparse, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
import core, validation

ap = argparse.ArgumentParser()
ap.add_argument("--seed", type=int, default=validation.SEED)
ap.add_argument("--n", type=int, default=validation.N_ITEMS)
ap.add_argument("--force", action="store_true")
a = ap.parse_args()
st = validation.Store()
if st.state_f.exists() and not a.force:
    sys.exit("human_state.json exists: you have already started labeling. Re-run with --force only if you intend to discard it.")
data, _ = core.load_csv_file(core.HERE / "data" / "reviews.csv")
reviews = {d["id"]: d for d in data}
labels = {r["review_id"]: r for r in json.loads(validation.LABELS_FILE.read_text())}
items, key = validation.build_set(reviews, labels, seed=a.seed, n=a.n)
st.dir.mkdir(parents=True, exist_ok=True)
st.items_f.write_text(json.dumps(items, ensure_ascii=False, indent=1))
st.key_f.write_text(json.dumps(key, ensure_ascii=False, indent=1))
if a.force and st.state_f.exists():
    st.state_f.unlink()
print(f"built {len(items)} items from a pool of {key['meta']['pool_size']} labeled reviews; seed {a.seed}; hash {validation.set_hash(items)}")
print("(allocation per AI category is stored in validation_ai_key.json and shown in the report after you lock)")
