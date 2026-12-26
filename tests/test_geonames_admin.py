"""GeoNames admin-code tables fill blank search display names only."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.search.documents import doc_from_entity  # noqa: E402
from meridian.search.geonames_admin import (  # noqa: E402
    apply_geonames_admin_names, load_lookups_from_env,
    parse_admin1_codes_ascii, parse_admin2_codes)


ADMIN1_FIXTURE = (
    "NL.07\tNorth Holland\tNorth Holland\t2749879\n"
    "NL.11\tSouth Holland\tSouth Holland\t2743698\n"
    "bad-line-without-tabs\n"
    "XX\tNoDot\tNoDot\t1\n"
)
ADMIN2_FIXTURE = (
    "NL.07.0363\tAmsterdam\tAmsterdam\t2759794\n"
    "NL.11.0518\tThe Hague\tThe Hague\t2747373\n"
    "NL.07\tTooShort\tTooShort\t1\n"
)


class GeoNamesAdminCodeTest(unittest.TestCase):
    def test_parse_admin1_skips_malformed_rows(self):
        table = parse_admin1_codes_ascii(ADMIN1_FIXTURE)
        self.assertEqual(set(table), {"NL.07", "NL.11"})
        self.assertEqual(table["NL.07"]["name"], "North Holland")

    def test_parse_admin2_requires_concatenated_codes(self):
        table = parse_admin2_codes(ADMIN2_FIXTURE)
        self.assertEqual(set(table), {"NL.07.0363", "NL.11.0518"})
        self.assertEqual(table["NL.11.0518"]["name"], "The Hague")

    def test_place_without_admin_name_is_filled_from_codes(self):
        lookups = {
            "admin1": parse_admin1_codes_ascii(ADMIN1_FIXTURE),
            "admin2": parse_admin2_codes(ADMIN2_FIXTURE),
        }
        doc = {
            "country_code": "NL",
            "admin1_code": "07",
            "admin2_code": "0363",
            "admin1_name": None,
            "admin2_name": None,
        }
        apply_geonames_admin_names(doc, lookups)
        self.assertEqual(doc["admin1_name"], "North Holland")
        self.assertEqual(doc["admin2_name"], "Amsterdam")
        self.assertEqual(
            doc["admin1_name_source"], "geonames.admin1CodesASCII")

    def test_existing_pdok_admin_name_is_not_overwritten(self):
        lookups = {
            "admin1": parse_admin1_codes_ascii(ADMIN1_FIXTURE),
            "admin2": parse_admin2_codes(ADMIN2_FIXTURE),
        }
        doc = doc_from_entity(
            {
                "entity_id": "11111111-1111-1111-1111-111111111111",
                "public_id": "mer:entity/nl-test",
                "entity_class": "boundary",
                "licence_domains": ["open"],
            },
            [{"predicate": "name", "value": "Utrecht"},
             {"predicate": "country_code", "value": "NL"},
             {"predicate": "admin1_name", "value": "Utrecht"},
             {"predicate": "admin1_code", "value": "26"},
             {"predicate": "admin2_code", "value": "0344"}],
            {"centroid": "POINT(5.12 52.09)", "bbox": (5.0, 52.0, 5.2, 52.2)},
            [], [])
        self.assertIsNotNone(doc)
        apply_geonames_admin_names(doc, lookups)
        self.assertEqual(doc["admin1_name"], "Utrecht")
        self.assertEqual(doc["admin2_name"], "Utrecht")
        self.assertNotIn("admin1_name_source", doc)

    def test_unknown_code_stays_blank(self):
        lookups = {
            "admin1": parse_admin1_codes_ascii(ADMIN1_FIXTURE),
            "admin2": parse_admin2_codes(ADMIN2_FIXTURE),
        }
        doc = {
            "country_code": "NL",
            "admin1_code": "99",
            "admin2_code": "0000",
            "admin1_name": None,
            "admin2_name": None,
        }
        apply_geonames_admin_names(doc, lookups)
        self.assertIsNone(doc["admin1_name"])
        self.assertIsNone(doc["admin2_name"])

    def test_missing_env_files_do_not_invent_names(self):
        old1 = os.environ.pop("MERIDIAN_GEONAMES_ADMIN1_CODES", None)
        old2 = os.environ.pop("MERIDIAN_GEONAMES_ADMIN2_CODES", None)
        try:
            lookups, evidence = load_lookups_from_env()
            self.assertEqual(lookups["admin1"], {})
            self.assertEqual(lookups["admin2"], {})
            self.assertIsNone(evidence["admin1"])
            self.assertIsNone(evidence["admin2"])
        finally:
            if old1 is not None:
                os.environ["MERIDIAN_GEONAMES_ADMIN1_CODES"] = old1
            if old2 is not None:
                os.environ["MERIDIAN_GEONAMES_ADMIN2_CODES"] = old2

    def test_loaded_file_records_hash_and_row_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "admin1CodesASCII.txt"
            path.write_text(ADMIN1_FIXTURE, encoding="utf-8")
            os.environ["MERIDIAN_GEONAMES_ADMIN1_CODES"] = str(path)
            os.environ.pop("MERIDIAN_GEONAMES_ADMIN2_CODES", None)
            try:
                lookups, evidence = load_lookups_from_env()
            finally:
                os.environ.pop("MERIDIAN_GEONAMES_ADMIN1_CODES", None)
        self.assertEqual(len(lookups["admin1"]), 2)
        self.assertTrue(evidence["admin1"]["loaded"])
        self.assertEqual(evidence["admin1"]["rows"], 2)
        self.assertEqual(len(evidence["admin1"]["sha256"]), 64)


if __name__ == "__main__":
    unittest.main()
