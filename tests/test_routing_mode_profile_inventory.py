#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing.mode_profile_inventory import (  # noqa: E402
    gate_mode_enablement,
    inventory_mode_profiles,
)


class ModeProfileInventoryTest(unittest.TestCase):
    def test_soft_modes_gated(self):
        inv = inventory_mode_profiles()
        self.assertFalse(inv["soft_mode_production_ready"])
        car = gate_mode_enablement("car")
        self.assertTrue(car["allowed"])
        ped = gate_mode_enablement("pedestrian")
        self.assertFalse(ped["allowed"])
        ped_ok = gate_mode_enablement(
            "pedestrian",
            soft_mode_gate_complete=True,
            rights_review_complete=True,
        )
        self.assertTrue(ped_ok["allowed"])
        self.assertFalse(ped_ok["production_ready"])


if __name__ == "__main__":
    unittest.main()
