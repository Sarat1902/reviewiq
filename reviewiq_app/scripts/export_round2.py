"""Round 2 of dissatisfied-review labeling: a second sample drawn from the reviews NOT in round 1 (pooled = a larger SRS per class)."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
import core, rootcause
n, per, outdir = int(sys.argv[1]), int(sys.argv[2]), Path(sys.argv[3])
data, _ = core.load_csv_file(core.HERE / "data" / "reviews.csv")
dis = [d for d in data if d["text"] and (d["rec"] == 0 or d["rating"] <= 2)]
r1 = {d["id"] for d in core.sample_by_stratum(dis, lambda d: d["cls"], 500, seed=11)}
rest = [d for d in dis if d["id"] not in r1]
s = core.sample_by_stratum(rest, lambda d: d["cls"], n, seed=12)
outdir.mkdir(parents=True, exist_ok=True)
for i in range(0, len(s), per):
    (outdir / f"chunk_{i // per:02d}.json").write_text(json.dumps(
        [{"review_id": d["id"], "class": d["cls"], "title": d["title"], "text": d["text"]} for d in s[i:i + per]], ensure_ascii=False))
print(len(s), "round-2 reviews; overlap with round 1:", len(r1 & {d['id'] for d in s}))
