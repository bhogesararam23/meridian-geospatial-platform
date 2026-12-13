"""HPMS Facility Type schema audit — evaluation only."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing.sources import hpms_schema as H  # noqa: E402


class HpmsSchemaTest(unittest.TestCase):
    def test_not_admitted(self):
        self.assertEqual(H.ADMISSION_STATUS, "not_admitted")
        self.assertTrue(H.EVALUATION_ONLY)

    def test_two_way(self):
        m = H.map_facility_type(2)
        self.assertEqual(m["oneway"], "no")
        self.assertEqual(m["confidence"], "source_asserted")

    def test_one_way_does_not_invent_orientation(self):
        for code in (1, 3):
            m = H.map_facility_type(code)
            self.assertEqual(m["oneway"], "unknown")
            self.assertEqual(m["geometry_direction"], "unknown")
            self.assertEqual(m["confidence"], "partial")

    def test_missing(self):
        m = H.map_facility_type(None)
        self.assertEqual(m["oneway"], "unknown")
        self.assertEqual(m["confidence"], "missing")

    def test_extract_aliases(self):
        self.assertEqual(H.extract_facility_type({"Facility_Type": 2}), 2)
        self.assertEqual(H.extract_facility_type({"facilitytype": "1"}), 1)
        self.assertIsNone(H.extract_facility_type({"road_name": "Main"}))

    def test_summarize_blocker(self):
        rows = [
            H.audit_feature({"Facility_Type": 1}),
            H.audit_feature({"Facility_Type": 2}),
            H.audit_feature({}),
        ]
        s = H.summarize_audit(rows)
        self.assertEqual(s["admission"], "not_admitted")
        self.assertEqual(s["one_way_without_geometry_orientation"], 1)
        self.assertIsNotNone(s["blocker"])


if __name__ == "__main__":
    unittest.main()
