#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.client.mobile_adoption_gate import gate_mobile_adoption  # noqa: E402


class MobileAdoptionGateTest(unittest.TestCase):
    def test_never_adopts(self):
        gate = gate_mobile_adoption(
            measured_benefit={"fps_delta": 5},
            evidence_refs=["bench://mobile"],
            product_demand=True,
        )
        self.assertTrue(gate["ok"])
        self.assertFalse(gate["adopt"])
        self.assertFalse(gate["scaffolded"])
        self.assertFalse(gate["rewrite_webgl2"])


if __name__ == "__main__":
    unittest.main()
