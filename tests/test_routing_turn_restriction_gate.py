#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing.turn_restriction_gate import (  # noqa: E402
    gate_turn_restriction_publish,
    score_turn_restriction_completeness,
)


class TurnRestrictionGateTest(unittest.TestCase):
    def test_unknown_without_denominator(self):
        score = score_turn_restriction_completeness(
            graph_id="g1",
            restriction_count=3,
            evidence_refs=["ref://a"],
        )
        self.assertEqual(score["status"], "unknown")
        self.assertFalse(score["production_wired"])
        gate = gate_turn_restriction_publish(score)
        self.assertFalse(gate["publishable"])
        self.assertFalse(gate["production_wired"])

    def test_present_with_refs(self):
        score = score_turn_restriction_completeness(
            graph_id="g1",
            restriction_count=5,
            edges_with_turns=20,
            evidence_refs=["bench://tr"],
        )
        self.assertEqual(score["status"], "present")
        gate = gate_turn_restriction_publish(score)
        self.assertTrue(gate["publishable"])
        self.assertFalse(gate["production_wired"])


if __name__ == "__main__":
    unittest.main()
