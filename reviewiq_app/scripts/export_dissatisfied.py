"""Export a class-stratified sample of dissatisfied reviews (not recommended or <=2 stars) as agent chunks."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
import core, rootcause
n, per, outdir = int(sys.argv[1]), int(sys.argv[2]), Path(sys.argv[3])
data, _ = core.load_csv_file(core.HERE / "data" / "reviews.csv")
dis = [d for d in data if d["text"] and (d["rec"] == 0 or d["rating"] <= 2)]
s = core.sample_by_stratum(dis, lambda d: d["cls"], n)
outdir.mkdir(parents=True, exist_ok=True)
for i in range(0, len(s), per):
    (outdir / f"chunk_{i // per:02d}.json").write_text(json.dumps(
        [{"review_id": d["id"], "class": d["cls"], "title": d["title"], "text": d["text"]} for d in s[i:i + per]], ensure_ascii=False))
(outdir.parent / "rootcause_instructions.txt").write_text(rootcause.instructions())
print(len(s), "reviews;", len(dis), "in population")
