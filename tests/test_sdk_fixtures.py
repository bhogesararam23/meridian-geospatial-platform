#!/usr/bin/env python3
"""Isolated SDK fixture helpers (no PostGIS / no live HTTP)."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sdks" / "python"))
sys.path.insert(0, str(ROOT))

from meridian_client.fixtures import (  # noqa: E402
    search_relevance_case,
    suite_document,
)
from meridian.search import relevance_eval as RE  # noqa: E402


class SdkFixturesTest(unittest.TestCase):
    def test_suite_scores(self):
        doc = suite_document([
            search_relevance_case(
                query_id="q1",
                expected_ids=["a"],
                ranked_ids=["b", "a"],
                query="alpha",
            ),
        ])
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "cases.json"
            path.write_text(json.dumps(doc), encoding="utf-8")
            loaded = json.loads(path.read_text(encoding="utf-8"))
        rep = RE.evaluate_suite(loaded["cases"], ks=(1, 2))
        self.assertEqual(rep["hit_rates"]["hit@2"], 1.0)
        self.assertAlmostEqual(rep["mrr"], 0.5)


if __name__ == "__main__":
    unittest.main()
