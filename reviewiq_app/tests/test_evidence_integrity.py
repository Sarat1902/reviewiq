"""Fails if any ORIGINAL validation evidence file is changed. Checksums were recorded when the evidence was preserved."""
import hashlib, sys
from pathlib import Path
ROOT = Path(__file__).parent.parent
MAN = ROOT / "results" / "validation_analysis" / "EVIDENCE_SHA256.txt"

def test_original_validation_evidence_unchanged():
    lines = [l.split() for l in MAN.read_text().splitlines() if l.strip()]
    assert len(lines) == 9
    for digest, rel in lines:
        got = hashlib.sha256((ROOT / "results" / "validation" / rel).read_bytes()).hexdigest()
        assert got == digest, f"{rel} was modified"

if __name__ == "__main__":
    test_original_validation_evidence_unchanged(); print("ok evidence unchanged")
