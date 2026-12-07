"""Build the DIAGNOSTIC blinded re-label set: the 29 reviews whose original human label looked inconsistent with the text
(reader judgment in results/validation_analysis/disagreement_review.csv) plus 11 control reviews the human had agreed with Claude on,
shuffled together so the rater cannot tell which are which.
This is NOT independent validation and does not replace the original result. Reads originals; never writes to results/validation/.
Usage: python scripts/build_rediagnostic_set.py [--force]"""
import csv, json, random, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
import core, validation as V, validation_sets as VS

SEED, N_CONTROL = 20261209, 11
out = V.HERE / "results" / "validation_rediag"
if (out / "human_state.json").exists() and "--force" not in sys.argv:
    sys.exit("human_state.json exists: relabeling already started. Use --force only to discard it.")
orig = V.Store()
pairs = orig.pairs()
rev = {int(r["review_id"]): r for r in csv.DictReader(open(V.HERE / "results" / "validation_analysis" / "disagreement_review.csv"))}
flagged = [p for p in pairs if p["id"] in rev and rev[p["id"]]["reader_classification"] == "human_label_contradicts_text"]
agreed = sorted((p for p in pairs if p["human"] == p["ai_category"]), key=lambda p: p["id"])
rng = random.Random(SEED)
controls = rng.sample(agreed, N_CONTROL)
chosen = [(p, "flagged") for p in flagged] + [(p, "control") for p in controls]
rng.shuffle(chosen)
items = [{"id": p["id"], "order": i, "cls": p["cls"], "title": p["title"], "text": p["text"]} for i, (p, _) in enumerate(chosen, 1)]
key = {"meta": {"kind": "rediagnostic", "seed": SEED, "n": len(items), "n_flagged": len(flagged), "n_control": len(controls),
                "note": "diagnostic only; original result unchanged"},
       "items": [{"id": p["id"], "group": g, "original_human": p["human"], "ai_category": p["ai_category"]} for p, g in chosen]}
cats = [{"key": k, "label": k.replace("_", " "), "definition": d, "family": None} for k, d in sorted(V.CATEGORIES.items())]  # same alphabetical order/wording as the original UI
schema = {"kind": "rediagnostic", "title": "Diagnostic re-label",
          "intro": "Label from the words only, using the same categories and wording as before. Some reviews you have seen; try not to recall your earlier answer. No star rating or Claude label is shown.",
          "categories": cats, "allow_secondary": False, "none_key": "none_unclear"}
out.mkdir(exist_ok=True)
(out / "items.json").write_text(json.dumps(items, ensure_ascii=False, indent=1))
(out / "key.json").write_text(json.dumps(key, ensure_ascii=False, indent=1))
(out / "schema.json").write_text(json.dumps(schema, indent=1))
print(f"built {len(items)} items ({len(flagged)} flagged + {len(controls)} controls), seed {SEED}; set hash {V.set_hash(items)}")
