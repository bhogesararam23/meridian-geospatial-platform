#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.archive.cas_replication_gate import gate_cas_replication  # noqa: E402


class CasReplicationGateTest(unittest.TestCase):
    def test_plans_without_copy(self):
        dig = "a" * 64
        gate = gate_cas_replication(
            required_digests=[dig],
            site_inventories={
                "eu": [dig],
                "us": [],
            },
            primary_site="eu",
        )
        self.assertTrue(gate["ok"])
        self.assertFalse(gate["copied"])
        self.assertFalse(gate["executed"])
        self.assertFalse(gate["digests_invented"])


if __name__ == "__main__":
    unittest.main()
