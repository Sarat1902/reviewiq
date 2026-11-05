"""Export a blind (no rating, no rule hits) stratified sample as chunk files for agents to label."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
import core
n, per, outdir = int(sys.argv[1]), int(sys.argv[2]), Path(sys.argv[3])
data, _ = core.load_csv_file(core.HERE / "data" / "reviews.csv")
core.annotate(data, core.load_rules(core.HERE / "rules.json"))
s = core.stratified_sample(data, n)
outdir.mkdir(parents=True, exist_ok=True)
for i in range(0, len(s), per):
    (outdir / f"chunk_{i // per:02d}.json").write_text(json.dumps(
        [{"review_id": d["id"], "title": d["title"], "text": d["text"]} for d in s[i:i + per]], ensure_ascii=False))
print(len(s), "reviews in", (len(s) + per - 1) // per, "chunks")
