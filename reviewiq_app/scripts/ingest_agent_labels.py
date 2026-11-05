"""Ingest labels written by Claude agents (no API key) and produce the same results file the API audit makes.
Usage: python scripts/ingest_agent_labels.py <n_sample> <labels_dir> <labeler description>
The sample is re-created deterministically (same seed as export_sample.py)."""
import json, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
import core, ai_audit

n, labels_dir, who = int(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
rules = core.load_rules(core.HERE / "rules.json")
data, _ = core.load_csv_file(core.HERE / "data" / "reviews.csv")
core.annotate(data, rules)
sample = core.stratified_sample(data, n)
got = {}
for f in sorted(labels_dir.glob("chunk_*.json")):
    for lb in json.loads(f.read_text()):
        got[lb["review_id"]] = lb
labeled, bad = [], 0
for d in sample:
    lb = got.get(d["id"])
    if not lb or lb.get("text_sentiment") not in ("positive", "neutral", "negative", "mixed"):
        bad += 1
        continue
    comps = [c for c in lb.get("complaints", []) if c.get("category") in ai_audit.AI_CATS]
    labeled.append({**d, "ai": ai_audit.validate_label({"text_sentiment": lb["text_sentiment"], "complaints": comps}, d)})
res = ai_audit.analyze(data, labeled, rules)
res["meta"] = dict(mock=False, model=who, sample_requested=n, sample_labeled=len(labeled), failed=bad, population=len(data),
                   prompt_version=ai_audit.PROMPT_VERSION, usage=dict(input_tokens=0, output_tokens=0, calls=0, est_cost_usd=None),
                   errors=[], created=time.strftime("%Y-%m-%d %H:%M:%S"), source="agent-labeled (no API key)")
out = core.HERE / "results" / "agent_results.json"
out.parent.mkdir(exist_ok=True)
out.write_text(json.dumps(res, indent=1))
print("labeled", len(labeled), "missing/invalid", bad, "->", out)
