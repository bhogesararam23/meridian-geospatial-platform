#!/usr/bin/env python3
"""Second road-source evaluation — research only, no admission."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing.sources.second_source_eval import (  # noqa: E402
    admission_gate,
    compare_to_tiger,
    evaluation_report,
    list_candidates,
)


class SecondSourceEvalTest(unittest.TestCase):
    def test_osm_blocked_from_admission(self):
        g = admission_gate("osm-highways")
        self.assertFalse(g["may_enter_admission_workflow"])
        self.assertEqual(g["admission"], "evaluation_only")

    def test_hpms_not_admitted(self):
        g = admission_gate("fhwa_hpms_arnold")
        self.assertFalse(g["may_enter_admission_workflow"])
        cmp = compare_to_tiger("fhwa_hpms_arnold")
        self.assertFalse(
            cmp["diffs"]["directional_metadata"]["same"])
        self.assertIn("Facility Type", cmp["blocker"] or "")

    def test_evaluation_report_isolates_osm(self):
        rep = evaluation_report()
        self.assertTrue(rep["osm_isolated"])
        ids = {c["id"] for c in list_candidates()}
        self.assertIn("us-census-tiger", ids)
        self.assertIn("fhwa_hpms_arnold", ids)
        self.assertIn("osm-highways", ids)
        self.assertIn("usgs-ntd", ids)
        self.assertIn("bts-ntad-roads", ids)
        tiger_gate = next(
            g for g in rep["admission_gates"]
            if g["source_id"] == "us-census-tiger")
        self.assertTrue(tiger_gate["may_enter_admission_workflow"])

    def test_usgs_ntd_quarantined_for_here_lineage(self):
        g = admission_gate("usgs-ntd")
        self.assertFalse(g["may_enter_admission_workflow"])
        self.assertEqual(g["admission"], "not_admitted")
        self.assertIn("HERE", g["reason"] or "")
        cmp = compare_to_tiger("usgs-ntd")
        self.assertEqual(
            cmp["compatible_with_tiger_product"], "pending_rights_review")

    def test_bts_ntad_not_admitted(self):
        g = admission_gate("bts-ntad-roads")
        self.assertFalse(g["may_enter_admission_workflow"])
        self.assertIn("directionality", (g["reason"] or "").lower())


if __name__ == "__main__":
    unittest.main()
