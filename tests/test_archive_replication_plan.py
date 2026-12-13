#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.archive.replication_plan import plan_replication  # noqa: E402

D1 = "a" * 64
D2 = "b" * 64
D3 = "c" * 64


class ReplicationPlanTest(unittest.TestCase):
    def test_missing_and_transfers(self):
        rep = plan_replication(
            required_digests=[D1, D2, "sha256:" + D3, "bad"],
            site_inventories={
                "us-east": [D1, D2, D3],
                "eu-west": [D1],
            },
            primary_site="us-east",
        )
        self.assertEqual(rep["required_count"], 3)
        self.assertEqual(rep["bad_required"], 1)
        self.assertEqual(rep["complete_sites"], ["us-east"])
        self.assertEqual(rep["incomplete_sites"], ["eu-west"])
        self.assertEqual(rep["transfer_count"], 2)
        digests = {t["digest"] for t in rep["transfers"]}
        self.assertEqual(digests, {D2, D3})


if __name__ == "__main__":
    unittest.main()
