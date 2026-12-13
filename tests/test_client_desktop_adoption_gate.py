#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.client.desktop_adoption_gate import (  # noqa: E402
    gate_desktop_adoption,
)


class DesktopAdoptionGateTest(unittest.TestCase):
    def test_never_adopts_without_review(self):
        gate = gate_desktop_adoption(
            candidate_id="tauri",
            measured_benefit={"cold_start_ms": 120},
            evidence_refs=["bench://desktop"],
            product_demand=True,
        )
        self.assertTrue(gate["ok"])
        self.assertFalse(gate["adopt"])
        self.assertFalse(gate["scaffolded"])
        self.assertTrue(gate["webgl2_retained"])


if __name__ == "__main__":
    unittest.main()
