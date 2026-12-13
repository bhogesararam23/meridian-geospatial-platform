#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing.ch_publish_gate import gate_ch_publish  # noqa: E402
from meridian.routing.ch_readiness import REQUIRED_EVIDENCE  # noqa: E402


class ChPublishGateTest(unittest.TestCase):
    def test_never_publishable(self):
        ev = {k: True for k in REQUIRED_EVIDENCE}
        gate = gate_ch_publish(
            graph_id="de-demo",
            readiness_evidence=ev,
            evidence_refs=["bench/ch_de.json"],
            measured_speedup=3.0,
            owner_adr_id="ADR-00XX",
        )
        self.assertTrue(gate["allowed"])
        self.assertFalse(gate["production_wired"])
        self.assertFalse(gate["publishable"])
        bare = gate_ch_publish(graph_id="de-demo")
        self.assertFalse(bare["allowed"])


if __name__ == "__main__":
    unittest.main()
