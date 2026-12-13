#!/usr/bin/env python3
"""Publishable-key origin binding (#14)."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.gateway import auth  # noqa: E402


class OriginBindingTest(unittest.TestCase):
    def test_empty_origins_allow_any(self):
        key = {"allowed_origins": []}
        auth.check_origin(key, {"origin": "https://evil.example"})

    def test_matching_origin(self):
        key = {"allowed_origins": ["https://map.example"]}
        auth.check_origin(key, {"origin": "https://map.example"})

    def test_wrong_origin_forbidden(self):
        key = {"allowed_origins": ["https://map.example"]}
        with self.assertRaises(auth.AuthError) as cm:
            auth.check_origin(key, {"origin": "https://evil.example"})
        self.assertEqual(cm.exception.status, 403)

    def test_referer_fallback(self):
        key = {"allowed_origins": ["https://map.example"]}
        auth.check_origin(
            key, {"referer": "https://map.example/app?x=1"})

    def test_missing_origin_forbidden_when_bound(self):
        key = {"allowed_origins": ["https://map.example"]}
        with self.assertRaises(auth.AuthError):
            auth.check_origin(key, {})


if __name__ == "__main__":
    unittest.main()
