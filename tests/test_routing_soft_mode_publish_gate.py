#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing.soft_mode_publish_gate import (  # noqa: E402
    gate_soft_mode_publish,
)


class SoftModePublishGateTest(unittest.TestCase):
    def test_never_production_ready(self):
        gate = gate_soft_mode_publish(
            edges=[
                {"edge_id": "e1", "bicycle": "yes", "foot": "yes"},
                {"edge_id": "e2", "bicycle": "unknown", "foot": "yes"},
            ],
            rights_review_complete=True,
            evidence_refs=["rights://ada"],
        )
        self.assertTrue(gate["ok"])
        self.assertFalse(gate["production_ready"])
        self.assertFalse(gate["any_production_ready"])
        self.assertFalse(gate["sidewalks_invented"])


if __name__ == "__main__":
    unittest.main()
