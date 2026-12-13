#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing.offline_package_gate import REQUIRED  # noqa: E402
from meridian.routing.offline_package_publish import (  # noqa: E402
    plan_offline_package_publish,
)


class OfflinePackagePublishTest(unittest.TestCase):
    def test_never_publishable(self):
        bare = plan_offline_package_publish(package_id="pkg-1")
        self.assertFalse(bare["publishable"])
        self.assertFalse(bare["production_ready"])
        self.assertFalse(bare["executed"])
        ev = {k: True for k in REQUIRED}
        full = plan_offline_package_publish(
            package_id="pkg-1", evidence=ev)
        self.assertTrue(full["score"]["complete"])
        self.assertFalse(full["publishable"])
        refused = plan_offline_package_publish(
            package_id="pkg-1",
            evidence=ev,
            soft_mode_production_ready=True,
        )
        self.assertTrue(refused["score"]["soft_mode_production_claim_refused"])
        self.assertFalse(refused["score"]["complete"])


if __name__ == "__main__":
    unittest.main()
