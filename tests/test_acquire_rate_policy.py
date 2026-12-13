#!/usr/bin/env python3
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.acquire import rate_policy  # noqa: E402


class RatePolicyTest(unittest.TestCase):
    def test_rate_from_card_and_table(self):
        cards = [
            {"dataset_id": "a", "access": {"rate_limit_per_sec": 1.5}},
            {"dataset_id": "b", "acquire": {"rate_per_sec": 4}},
            {"dataset_id": "c"},
        ]
        self.assertEqual(rate_policy.rate_from_card(cards[0]), 1.5)
        self.assertEqual(rate_policy.rate_from_card(cards[1]), 4.0)
        self.assertEqual(rate_policy.rate_from_card(cards[2]), 2.0)
        table = rate_policy.build_rate_table(cards, default=2.0)
        self.assertEqual(table["default"], 2.0)
        self.assertEqual(table["datasets"]["a"], 1.5)
        self.assertEqual(table["datasets"]["b"], 4.0)
        self.assertEqual(table["datasets"]["c"], 2.0)

    def test_write_rate_table(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "rates.json"
            rate_policy.write_rate_table(
                {"default": 3, "datasets": {"x": 1.0, "y": 0}}, path)
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(data["default"], 3.0)
            self.assertEqual(data["datasets"], {"x": 1.0})


if __name__ == "__main__":
    unittest.main()
