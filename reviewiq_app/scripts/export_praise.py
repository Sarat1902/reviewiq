"""Export a class-stratified sample of happy reviews (recommended and >=4 stars) for praise-theme labeling."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
import core, rootcause
n, per, outdir = int(sys.argv[1]), int(sys.argv[2]), Path(sys.argv[3])
data, _ = core.load_csv_file(core.HERE / "data" / "reviews.csv")
happy = [d for d in data if d["text"] and d["rec"] == 1 and d["rating"] >= 4]
s = core.sample_by_stratum(happy, lambda d: d["cls"], n, min_each=8, seed=21)
outdir.mkdir(parents=True, exist_ok=True)
for i in range(0, len(s), per):
    (outdir / f"chunk_{i // per:02d}.json").write_text(json.dumps(
        [{"review_id": d["id"], "class": d["cls"], "title": d["title"], "text": d["text"]} for d in s[i:i + per]], ensure_ascii=False))
(outdir.parent / "praise_instructions.txt").write_text(rootcause.praise_instructions())
print(len(s), "happy reviews;", len(happy), "in population")
