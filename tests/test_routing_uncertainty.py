"""Routing directionality uncertainty classification."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing.uncertainty import (  # noqa: E402
    edge_uncertainty, summarize_uncertainty,
)


class RoutingUncertaintyTest(unittest.TestCase):
    def test_unknown_exploratory(self):
        r = edge_uncertainty({"oneway": "unknown"})
        self.assertEqual(r["uncertainty"], "unknown")
        self.assertTrue(r["exploratory_both_ways"])
        self.assertFalse(r["safe_for_verified_oneway_routing"])

    def test_asserted_bidirectional(self):
        r = edge_uncertainty({"oneway": "no"})
        self.assertEqual(r["uncertainty"], "asserted")
        self.assertTrue(r["safe_for_verified_oneway_routing"])

    def test_summarize_tiger_like(self):
        edges = [{"oneway": "unknown"} for _ in range(10)]
        s = summarize_uncertainty(edges)
        self.assertEqual(s["counts"]["unknown"], 10)
        self.assertFalse(s["verified_oneway_ready"])


if __name__ == "__main__":
    unittest.main()
