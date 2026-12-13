"""Coverage intelligence aggregation helpers."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.coverage_intel import (  # noqa: E402
    answer_coverage_questions,
    expected_feature_gaps,
    freshness_report,
    package_structure_gap,
    routing_directionality_gap,
    source_overlap_report,
    summarize_layer_rows,
)


class CoverageIntelTest(unittest.TestCase):
    def test_summarize_layers(self):
        rows = [
            {"layer": "roads", "scope": "de", "cell_count": 10,
             "entity_count": 100, "source_dataset_id": "tiger_de",
             "licence_domain": "us_gov"},
            {"layer": "roads", "scope": "de", "cell_count": 5,
             "entity_count": 20, "source_dataset_id": "tiger_de"},
            {"layer": "places", "scope": "de", "cell_count": 0,
             "entity_count": 0},
        ]
        s = summarize_layer_rows(rows)
        self.assertEqual(s["total_cell_count"], 15)
        self.assertEqual(s["total_entity_count"], 120)
        self.assertIn("places:de", s["incomplete_layers"])
        roads = [x for x in s["layers"] if x["layer"] == "roads"][0]
        self.assertTrue(roads["usable"])
        self.assertEqual(roads["cell_count"], 15)

    def test_directionality_gap_unknown(self):
        g = routing_directionality_gap({
            "total": 100, "unknown": 100, "yes": 0, "reverse": 0, "no": 0,
        })
        self.assertFalse(g["directional_routing_ready"])
        self.assertIsNotNone(g["reason"])

    def test_directionality_gap_ready(self):
        g = routing_directionality_gap({
            "total": 50, "unknown": 0, "yes": 10, "reverse": 5, "no": 35,
        })
        self.assertTrue(g["directional_routing_ready"])

    def test_answer_questions(self):
        s = summarize_layer_rows([
            {"layer": "roads", "scope": "de", "cell_count": 1,
             "entity_count": 1, "source_dataset_id": "tiger",
             "licence_domain": "us_gov"},
        ])
        q = answer_coverage_questions(
            s, directionality={"total": 10, "unknown": 10},
            attribute_conflicts={"has_conflicts": True,
                                 "conflict_field_count": 2,
                                 "entity_id": "e1",
                                 "worst_severity": "high",
                                 "cross_licence_domain": True},
            freshness={"stale": [{"key": "places:de"}],
                       "fresh": [], "unknown_age": []},
            soft_mode={"missing_fields": ["sidewalk", "cycleway"],
                       "evaluation_only_blocked": ["osm-highways"]},
            spatial_subscriptions={"subscription_count": 2,
                                   "overlap_count": 1},
            soft_mode_rights={
                "source_id": "local-ada-gis",
                "may_admit": False,
                "hard_blocked": False,
                "completed_steps": 0,
            })
        self.assertIn("roads:de", q["regions_with_usable_data"])
        self.assertTrue(q["questions"]["poor_directional_routing"])
        self.assertEqual(q["sources"], ["tiger"])
        self.assertTrue(q["questions"]["has_attribute_conflicts"])
        self.assertTrue(q["questions"]["high_severity_conflicts"])
        self.assertTrue(q["questions"]["has_stale_layers"])
        self.assertEqual(q["attribute_conflicts"]["conflict_field_count"], 2)
        self.assertEqual(q["attribute_conflicts"]["worst_severity"], "high")
        self.assertEqual(
            q["questions"]["missing_soft_mode_fields"],
            ["sidewalk", "cycleway"])
        self.assertIn("osm-highways",
                      q["soft_mode_gaps"]["evaluation_only_blocked"])
        self.assertTrue(q["questions"]["has_overlapping_subscriptions"])
        self.assertEqual(q["spatial_subscriptions"]["overlap_count"], 1)
        self.assertEqual(q["soft_mode_rights"]["source_id"], "local-ada-gis")
        self.assertFalse(q["soft_mode_rights"]["may_admit"])

    def test_uncertainty_summary_shape(self):
        from meridian.routing.uncertainty import summarize_uncertainty
        edges = [{"oneway": "unknown"} for _ in range(5)]
        edges.append({"oneway": "no"})
        u = summarize_uncertainty(edges)
        g = routing_directionality_gap(u)
        self.assertFalse(g["directional_routing_ready"])
        self.assertEqual(g["unknown"], 5)
        self.assertEqual(g["asserted"], 1)

    def test_freshness_report(self):
        rows = [
            {"layer": "roads", "scope": "de",
             "updated_at": "2026-11-01T00:00:00Z"},
            {"layer": "places", "scope": "de",
             "updated_at": "2020-01-01T00:00:00Z"},
            {"layer": "elev", "scope": "de"},
        ]
        f = freshness_report(
            rows, as_of="2026-12-13T00:00:00Z", stale_after_days=180)
        self.assertEqual(len(f["fresh"]), 1)
        self.assertEqual(f["fresh"][0]["key"], "roads:de")
        self.assertEqual(f["stale"][0]["key"], "places:de")
        self.assertIn("elev:de", f["unknown_age"])

    def test_source_overlap_and_feature_gaps(self):
        rows = [
            {"layer": "roads", "scope": "de", "cell_count": 1,
             "entity_count": 1, "source_dataset_id": "tiger_de",
             "licence_domain": "us_gov"},
            {"layer": "roads", "scope": "de", "cell_count": 1,
             "entity_count": 1, "source_dataset_id": "hpms_sample",
             "licence_domain": "us_gov"},
            {"layer": "roads", "scope": "de", "cell_count": 1,
             "entity_count": 1, "source_dataset_id": "eval_osm",
             "licence_domain": "odbl_eval"},
        ]
        ov = source_overlap_report(rows)
        self.assertEqual(ov["overlap_count"], 1)
        self.assertEqual(ov["cross_licence_overlap_count"], 1)
        s = summarize_layer_rows(rows)
        gaps = expected_feature_gaps(
            s, ["roads", "places", "elevation"])
        self.assertEqual(gaps["missing_features"], ["places", "elevation"])
        self.assertFalse(gaps["complete"])
        q = answer_coverage_questions(
            s, source_overlaps=ov, feature_gaps=gaps)
        self.assertTrue(q["questions"]["has_multi_source_overlaps"])
        self.assertTrue(q["questions"]["has_cross_licence_overlaps"])
        self.assertEqual(
            q["questions"]["missing_expected_features"],
            ["places", "elevation"])

    def test_package_structure_gap(self):
        g = package_structure_gap({
            "ok": False,
            "edge_qc": {"issue_count": 2},
            "turn_qc": {"issue_count": 0},
            "directionality": {
                "directionality_completeness": 0.0,
                "exploratory_both_ways_edges": 10,
            },
            "generation_id": "g1",
        })
        self.assertTrue(g["known"])
        self.assertFalse(g["structure_ok"])
        q = answer_coverage_questions(
            {"layers": [], "incomplete_layers": [], "sources": [],
             "licences": []},
            package_structure={
                "ok": False,
                "edge_qc": {"issue_count": 1},
                "turn_qc": {"issue_count": 0},
                "directionality": {},
            },
        )
        self.assertTrue(q["questions"]["package_structure_issues"])


if __name__ == "__main__":
    unittest.main()

