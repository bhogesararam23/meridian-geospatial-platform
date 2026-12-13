"""Directionality completeness model — no invented one-way claims."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing.directionality import (  # noqa: E402
    CONFIDENCE, admission_rules, assert_admission_safe,
    is_exploratory_both_ways, is_source_asserted,
    mrgbin_oneway_u8, normalize_oneway, summarize_edges, traversal_dirs,
)
from meridian.routing.engine import _edge_dirs  # noqa: E402


class DirectionalityTest(unittest.TestCase):
    def test_normalize_tokens(self):
        self.assertEqual(normalize_oneway("yes"), "yes")
        self.assertEqual(normalize_oneway("reverse"), "reverse")
        self.assertEqual(normalize_oneway("no"), "no")
        self.assertEqual(normalize_oneway("unknown"), "unknown")
        self.assertEqual(normalize_oneway(None), "unknown")
        self.assertEqual(normalize_oneway(""), "unknown")
        self.assertEqual(normalize_oneway("both"), "no")
        # Never invent asserted bidirectional from garbage.
        self.assertEqual(normalize_oneway("maybe"), "unknown")

    def test_unknown_is_not_asserted_no(self):
        self.assertTrue(is_exploratory_both_ways("unknown"))
        self.assertFalse(is_source_asserted("unknown"))
        self.assertTrue(is_source_asserted("no"))
        self.assertFalse(is_exploratory_both_ways("no"))
        # Both expand to f+b for routing, but confidence differs.
        self.assertEqual(traversal_dirs("unknown"), traversal_dirs("no"))
        self.assertEqual(CONFIDENCE["unknown"], "source_missing")
        self.assertEqual(CONFIDENCE["no"], "source_asserted")

    def test_engine_edge_dirs_parity(self):
        self.assertEqual(_edge_dirs({"oneway": "yes"}), ["f"])
        self.assertEqual(_edge_dirs({"oneway": "reverse"}), ["b"])
        self.assertEqual(_edge_dirs({"oneway": "no"}), ["f", "b"])
        self.assertEqual(_edge_dirs({"oneway": "unknown"}), ["f", "b"])

    def test_tiger_style_summary_all_unknown(self):
        edges = [{"edge_id": i, "oneway": "unknown"} for i in range(100)]
        s = summarize_edges(edges, source="tiger")
        self.assertTrue(s["all_unknown"])
        self.assertEqual(s["directionality_completeness"], 0.0)
        self.assertEqual(s["exploratory_both_ways_edges"], 100)
        self.assertIn("exploratory", s["notes"])

    def test_mixed_completeness(self):
        edges = [
            {"oneway": "yes"},
            {"oneway": "no"},
            {"oneway": "unknown"},
            {"oneway": "reverse"},
        ]
        s = summarize_edges(edges)
        self.assertEqual(s["counts"]["yes"], 1)
        self.assertEqual(s["counts"]["unknown"], 1)
        self.assertEqual(s["asserted_edges"], 3)
        self.assertAlmostEqual(s["directionality_completeness"], 0.75)

    def test_mrgbin_u8_collapses_no_and_unknown(self):
        # Documented format limitation — package JSON retains the string.
        self.assertEqual(mrgbin_oneway_u8("yes"), 1)
        self.assertEqual(mrgbin_oneway_u8("reverse"), 2)
        self.assertEqual(mrgbin_oneway_u8("no"), 0)
        self.assertEqual(mrgbin_oneway_u8("unknown"), 0)

    def test_admission_rules_forbid_invented_bidirectional(self):
        rules = admission_rules()
        ids = {r["id"] for r in rules["rules"]}
        self.assertIn("preserve_unknown", ids)
        self.assertIn("no_geometry_invention", ids)
        ok = assert_admission_safe([
            {"oneway": "no"},
            {"oneway": "unknown"},
        ])
        self.assertTrue(ok["ok"])
        bad = assert_admission_safe([
            {"oneway": "no", "directionality_source": "invented"},
            {"oneway": "no", "oneway_provenance": "unknown"},
        ])
        self.assertFalse(bad["ok"])
        self.assertEqual(bad["violation_count"], 2)


if __name__ == "__main__":
    unittest.main()
