"""Search documents keep admin self-names for province and municipality classes."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.search.documents import doc_from_entity  # noqa: E402


def _entity(cls: str) -> dict:
    return {
        "entity_id": "11111111-1111-1111-1111-111111111111",
        "public_id": "mer:entity/nl-test",
        "entity_class": cls,
        "licence_domains": ["open"],
    }


def _geom() -> dict:
    return {
        "centroid": "POINT(5.12 52.09)",
        "bbox": (5.0, 52.0, 5.2, 52.2),
    }


class SearchDocumentAdminNamesTest(unittest.TestCase):
    def test_province_uses_its_own_name_as_admin1(self):
        doc = doc_from_entity(
            _entity("first_order_admin"),
            [{"predicate": "name", "value": "Utrecht"},
             {"predicate": "country_code", "value": "NL"},
             {"predicate": "admin1_code", "value": "26"}],
            _geom(), [], [])
        self.assertIsNotNone(doc)
        self.assertEqual(doc["admin1_name"], "Utrecht")
        self.assertIsNone(doc["admin2_name"])
        self.assertEqual(doc["feature_type"], "region")

    def test_municipality_keeps_parent_province_and_own_name(self):
        doc = doc_from_entity(
            _entity("boundary"),
            [{"predicate": "name", "value": "Utrecht"},
             {"predicate": "country_code", "value": "NL"},
             {"predicate": "admin1_name", "value": "Utrecht"},
             {"predicate": "admin1_code", "value": "26"},
             {"predicate": "admin2_code", "value": "0344"}],
            _geom(), [], [])
        self.assertIsNotNone(doc)
        self.assertEqual(doc["admin1_name"], "Utrecht")
        self.assertEqual(doc["admin2_name"], "Utrecht")
        self.assertEqual(doc["entity_class"], "boundary")


if __name__ == "__main__":
    unittest.main()
