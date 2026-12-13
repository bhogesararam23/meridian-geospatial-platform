#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.ops.graceful_deploy import compose_release_rehearsal  # noqa: E402


class GracefulDeployComposeTest(unittest.TestCase):
    def test_compose_stays_incomplete(self):
        plan = compose_release_rehearsal(
            release_id="r2",
            rollback_release_id="r1",
        )
        self.assertTrue(plan["ok"])
        self.assertFalse(plan["deploy_complete"])
        self.assertFalse(plan["rollback_complete"])
        self.assertFalse(plan["executed"])
        self.assertEqual(plan["deploy"]["release_id"], "r2")
        self.assertEqual(plan["rollback"]["rollback_release_id"], "r1")


if __name__ == "__main__":
    unittest.main()
