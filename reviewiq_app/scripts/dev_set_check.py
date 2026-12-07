"""ONE-TIME development-set check (not evidence). v2 labels vs the ORIGINAL human labels on the original 100 reviews.
The v2 instructions were written after the disagreements on these same reviews were seen, so any improvement here is optimistic
by construction and must not be reported as validation. Run once; do not tune the prompt against this output."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
import validation as V, rootcause_v2 as R
pairs = V.Store().pairs()
v2 = {x["review_id"]: x for x in json.loads((V.HERE / "results/labels/v2/ai_labels_v2_pool1000.json").read_text())}
rows = [(p["human"], v2[p["id"]]["primary_issue"], p["ai_category"]) for p in pairs]
det = sum(h == a for h, a, _ in rows) / 100
fam = sum(R.DETAIL_FAMILY[h] == R.DETAIL_FAMILY[a] for h, a, _ in rows) / 100
v1d = sum(h == o for h, _, o in rows) / 100
v1f = sum(R.DETAIL_FAMILY[h] == R.DETAIL_FAMILY[o] for h, _, o in rows) / 100
res = {"WARNING": "DEVELOPMENT SET. v2 instructions were written after seeing these disagreements. Optimistic by construction. NOT validation.",
       "v1_labels_vs_original_human": {"detail": v1d, "family": v1f}, "v2_labels_vs_original_human": {"detail": det, "family": fam}, "n": 100}
(V.HERE / "results/validation_analysis/v2_on_dev_set.json").write_text(json.dumps(res, indent=1))
print(json.dumps(res, indent=1))
