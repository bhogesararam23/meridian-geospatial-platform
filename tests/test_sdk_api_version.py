#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "sdks" / "python"))

from meridian_client.api_version import (  # noqa: E402
    accept_headers,
    negotiate,
    parse_server_versions,
)


class SdkApiVersionTest(unittest.TestCase):
    def test_negotiate_with_and_without_caps(self):
        bare = negotiate(client_major=1)
        self.assertTrue(bare["ok"])
        self.assertEqual(bare["agreed_major"], 1)
        self.assertIn("Accept-Version", bare["headers"])
        ok = negotiate(
            client_major=1,
            capabilities={"api_versions": [1], "version": "1.2.0"},
        )
        self.assertTrue(ok["ok"])
        bad = negotiate(
            client_major=1,
            capabilities={"api_versions": [2]},
        )
        self.assertFalse(bad["ok"])
        parsed = parse_server_versions({"version": "1.0.0"})
        self.assertEqual(parsed["supported_majors"], [1])
        with self.assertRaises(ValueError):
            accept_headers(major=99)


if __name__ == "__main__":
    unittest.main()
