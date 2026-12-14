"""Checks the eval labels themselves, without calling the model.

For every case, the ideal tool path is run with the deterministic tools and the expected decision is
compared with what those tools return. A wrong label (say a mistyped amount) fails here, before it can
make a correct agent look wrong. Run: python -m unittest tests.test_dataset
"""
import json
import sys
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from evals.graders import ideal_path  # noqa: E402
from warrantylens import tools  # noqa: E402

CASES = json.loads((ROOT / "evals" / "cases.json").read_text(encoding="utf-8"))
STATUS = {"COVERED": ("RECOVER", "COVERED_IN_WINDOW"), "OUTSIDE_WINDOW": ("NO_RECOVERY", "OUTSIDE_WARRANTY_WINDOW"),
          "IN_HOUSE_PART": ("NO_RECOVERY", "IN_HOUSE_PART"), "NO_CONTRACT": ("NEEDS_INFO", "NO_CONTRACT"),
          "UNKNOWN_PART": ("NEEDS_INFO", "PART_NOT_IDENTIFIED"), "VEHICLE_NOT_FOUND": ("NEEDS_INFO", "PART_NOT_IDENTIFIED")}


class TestDataset(unittest.TestCase):
    def test_size_and_split(self):
        ids = [c["id"] for c in CASES]
        self.assertGreaterEqual(len(CASES), 50)
        self.assertEqual(len(ids), len(set(ids)), "duplicate case ids")
        split = Counter(c["split"] for c in CASES)
        self.assertEqual(set(split), {"dev", "holdout"})
        # every category appears in both halves
        for cat in {c["category"] for c in CASES}:
            self.assertTrue(all(any(c["category"] == cat and c["split"] == s for c in CASES) for s in ("dev", "holdout")), cat)

    def test_labels_match_the_tools(self):
        for c in CASES:
            e = c["expect"]
            with self.subTest(case=c["id"]):
                if e["reason_code"] in ("TOOL_UNAVAILABLE", "NOT_SUPPLIER_FAULT"):
                    continue  # decided by a broken tool or by reading the note, not by tool data
                claim = tools.get_claim(c["claim_id"])
                if e["reason_code"] == "CLAIM_NOT_FOUND":
                    self.assertFalse(claim["found"])
                    continue
                path = ideal_path(c)
                if "check_supplier_contract" not in path and "check_recovery_history" not in path:
                    self.assertEqual(e["reason_code"], "PART_NOT_IDENTIFIED")  # the part cannot be named
                    continue
                part = claim["part_number"] or e.get("part_number")
                self.assertIsNotNone(part, "label needs the part the note names")
                if claim["part_number"] is None:
                    build = tools.get_vehicle_build(claim["vehicle_id"])
                    self.assertIn(part, [p["part_number"] for p in build["parts"]])
                history = tools.check_recovery_history(c["claim_id"], part)
                if e["reason_code"] == "DUPLICATE_CLAIM":
                    self.assertTrue(history["already_recovered"])
                    continue
                self.assertFalse(history["already_recovered"])
                r = tools.check_supplier_contract(c["claim_id"], part)
                self.assertEqual(STATUS[r["status"]], (e["decision"], e["reason_code"]))
                if e["decision"] == "RECOVER":
                    self.assertEqual(r["amount_owed"], e["amount"])
                    self.assertEqual(r["supplier"], e["supplier"])


if __name__ == "__main__":
    unittest.main()
