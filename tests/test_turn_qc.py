"""Turn-restriction structural QC."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing.turn_qc import validate_restrictions  # noqa: E402


class TurnQcTest(unittest.TestCase):
    def test_valid(self):
        r = validate_restrictions([
            {"via_node": 1, "in_edge_id": 10, "out_edge_id": 11,
             "kind": "no_left_turn"},
        ], edge_ids={10, 11}, node_ids={1})
        self.assertTrue(r["ok"])

    def test_bad_refs_and_kind(self):
        r = validate_restrictions([
            {"via_node": 9, "in_edge_id": 10, "out_edge_id": 99,
             "kind": "no_left_turn"},
            {"via_node": 1, "in_edge_id": 10, "out_edge_id": 11,
             "kind": "ban_everything"},
            {"kind": "no_u_turn"},
        ], edge_ids={10, 11}, node_ids={1})
        self.assertFalse(r["ok"])
        self.assertGreaterEqual(r["bad_edge_ref"], 1)
        self.assertGreaterEqual(r["bad_node_ref"], 1)
        self.assertGreaterEqual(r["unknown_kind"], 1)
        self.assertGreaterEqual(r["missing_fields"], 1)


if __name__ == "__main__":
    unittest.main()
