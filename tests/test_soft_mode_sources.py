#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing import soft_mode_inventory as inv  # noqa: E402
from meridian.routing import soft_mode_sources as src  # noqa: E402


class SoftModeSourcesTest(unittest.TestCase):
    def test_osm_stays_evaluation_only(self):
        osm = [c for c in src.list_candidates() if c["id"] == "osm-highways"]
        self.assertEqual(len(osm), 1)
        self.assertEqual(osm[0]["status"], "evaluation_only")

    def test_gap_analysis_blocks_osm_fillers(self):
        edges = [{"access_vehicle": "yes", "oneway": "unknown"}]
        report = inv.inventory_edge_fields(edges)
        gaps = src.soft_mode_coverage_gaps(report)
        self.assertIn("sidewalk", gaps["missing_fields"])
        self.assertIn("osm-highways", gaps["evaluation_only_blocked"])
        # OSM must not appear as a product filler.
        for fillers in gaps["candidate_fillers"].values():
            self.assertNotIn("osm-highways", fillers)

    def test_usgs_ntd_not_admitted_and_rights_checklist(self):
        ntd = [c for c in src.list_candidates() if c["id"] == "usgs-ntd"]
        self.assertEqual(len(ntd), 1)
        self.assertEqual(ntd[0]["status"], "candidate_not_admitted")
        self.assertIn("HERE", ntd[0]["licence_note"])
        chk = src.rights_review_checklist("usgs-ntd")
        self.assertTrue(chk["ok"])
        self.assertFalse(chk["may_admit"])
        self.assertFalse(chk["hard_blocked"])
        self.assertEqual(chk["completed_steps"], 0)
        osm = src.rights_review_checklist("osm-highways")
        self.assertTrue(osm["hard_blocked"])
        self.assertFalse(osm["may_admit"])

    def test_cli_soft_mode_rights(self):
        import json
        import subprocess
        out = subprocess.check_output(
            [
                sys.executable, "-m", "meridian", "coverage",
                "soft-mode-rights", "--source-id", "local-ada-gis",
            ],
            cwd=str(ROOT),
            text=True,
        )
        doc = json.loads(out)
        self.assertEqual(doc["source_id"], "local-ada-gis")
        self.assertFalse(doc["may_admit"])


if __name__ == "__main__":
    unittest.main()
