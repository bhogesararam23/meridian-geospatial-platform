#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.tile.content_addressed_verify import (  # noqa: E402
    plan_content_addressed_verify,
)


class ContentAddressedVerifyTest(unittest.TestCase):
    def test_no_activation(self):
        dig = "ab" + ("0" * 62)
        plan = plan_content_addressed_verify(
            release_id="r1",
            tileset_id="ts1",
            digests=[dig],
        )
        self.assertTrue(plan["ok"])
        self.assertFalse(plan["activated"])
        self.assertFalse(plan["digests_invented"])
        self.assertFalse(plan["executed"])


if __name__ == "__main__":
    unittest.main()
