#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing.landmark_inventory import (  # noqa: E402
    gate_alt_enablement,
    inventory_landmarks,
)


class LandmarkInventoryTest(unittest.TestCase):
    def test_gate(self):
        inv = inventory_landmarks(
            graph_id="g1",
            landmarks=[
                {"landmark_id": "L1", "digest": "abc"},
                {"landmark_id": "L2"},
            ],
        )
        self.assertEqual(inv["with_distances_count"], 1)
        self.assertFalse(inv["production_wired"])
        blocked = gate_alt_enablement(
            inv, measured_speedup=2.0, evidence_refs=["bench.json"])
        self.assertFalse(blocked["allowed"])
        complete = inventory_landmarks(
            graph_id="g1",
            landmarks=[
                {"landmark_id": "L1", "digest": "a"},
                {"landmark_id": "L2", "digest": "b"},
            ],
        )
        ok = gate_alt_enablement(
            complete, measured_speedup=2.0,
            evidence_refs=["bench.json"])
        self.assertTrue(ok["allowed"])
        self.assertFalse(ok["production_wired"])


if __name__ == "__main__":
    unittest.main()
