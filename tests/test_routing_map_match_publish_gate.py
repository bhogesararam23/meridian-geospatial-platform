#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing.map_match_publish_gate import (  # noqa: E402
    gate_map_match_publish,
)


class MapMatchPublishGateTest(unittest.TestCase):
    def test_winner_null_blocks(self):
        bare = gate_map_match_publish(bakeoff={"winner": None})
        self.assertFalse(bare["allowed"])
        self.assertFalse(bare["production_wired"])
        full = gate_map_match_publish(
            bakeoff={"winner": "viterbi"},
            evidence_refs=["traces/de.json"],
            owner_adr_id="ADR-00YY",
            regional_trace_corpus=True,
        )
        self.assertTrue(full["allowed"])
        self.assertFalse(full["publishable"])
        self.assertFalse(full["production_wired"])


if __name__ == "__main__":
    unittest.main()
