"""Quality profile selection for unnamed geographic classes (GEO-0015)."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.quality.engine import (  # noqa: E402
    QualityEngine,
    resolve_profile,
)


class QualityProfileTest(unittest.TestCase):
    def test_default_place_still_requires_name(self):
        profile = resolve_profile("default", "place")
        self.assertEqual(profile["required_attrs"], ["name"])
        self.assertFalse(profile["geom_required"])
        self.assertEqual(profile["entity_class"], "place")

    def test_default_building_does_not_require_name(self):
        profile = resolve_profile("default", "building")
        self.assertEqual(profile["required_attrs"], [])
        self.assertTrue(profile["geom_required"])
        self.assertEqual(profile["entity_class"], "building")

    def test_default_road_applies_class_profile(self):
        profile = resolve_profile("default", "road")
        self.assertEqual(profile["required_attrs"], [])
        self.assertTrue(profile["geom_required"])

    def test_explicit_city_profile_is_not_overridden_by_class(self):
        profile = resolve_profile("city", "building")
        self.assertEqual(profile["required_attrs"], ["name"])
        self.assertTrue(profile["geom_required"])

    def test_unnamed_building_schema_passes_and_missing_geom_rejects(self):
        engine = QualityEngine(conn=None)
        building = resolve_profile("default", "building")
        unnamed = {
            "attributes": {"source_local_id": "bgt-1"},
            "geometry_wkb": None,
        }
        outcome, evidence = engine._r_schema(unnamed, building)
        self.assertEqual(outcome, "pass")
        self.assertEqual(evidence["checked"], [])
        geom_outcome, geom_evidence = engine._r_geometry_valid(
            unnamed, building)
        self.assertEqual(geom_outcome, "reject")
        self.assertIn("geometry required", geom_evidence["reason"])

    def test_default_place_missing_name_is_warning(self):
        engine = QualityEngine(conn=None)
        place = resolve_profile("default", "place")
        outcome, evidence = engine._r_schema(
            {"attributes": {}}, place)
        self.assertEqual(outcome, "warning")
        self.assertEqual(evidence["missing"], ["name"])


if __name__ == "__main__":
    unittest.main()
