#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.search.cache_keys import build_cache_key  # noqa: E402


class SearchCacheKeysTest(unittest.TestCase):
    def test_stable_and_sensitive(self):
        a = build_cache_key(
            kind="autocomplete",
            params={"q": "Ber", "lang": "de"},
            generation_ids=["g2", "g1"],
        )
        b = build_cache_key(
            kind="autocomplete",
            params={"lang": "de", "q": "Ber"},
            generation_ids=["g1", "g2"],
        )
        self.assertEqual(a["key"], b["key"])
        c = build_cache_key(
            kind="autocomplete",
            params={"q": "Ber", "lang": "en"},
            generation_ids=["g1", "g2"],
        )
        self.assertNotEqual(a["key"], c["key"])


if __name__ == "__main__":
    unittest.main()
