#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sdks" / "python"))

from meridian_client.auth import (  # noqa: E402
    apply_auth_headers,
    auth_mode_inventory,
    bearer_header,
)


class SdkAuthHelpersTest(unittest.TestCase):
    def test_bearer_and_inventory(self):
        h = bearer_header("test-key")
        self.assertEqual(h["Authorization"], "Bearer test-key")
        inv = auth_mode_inventory()
        self.assertFalse(inv["credentials_invented"])
        merged = apply_auth_headers({"X-Trace": "1"}, api_key="abc")
        self.assertEqual(merged["Authorization"], "Bearer abc")
        self.assertEqual(merged["X-Trace"], "1")


if __name__ == "__main__":
    unittest.main()
