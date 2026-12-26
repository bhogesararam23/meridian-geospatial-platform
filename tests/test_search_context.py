"""Comma-separated admin context helpers (GEO-0015 ranking 1.4)."""
import unittest

from meridian.search.context import (
    admin_fields_match_context,
    doc_matches_resolved_context,
    empty_resolution,
    filter_candidates_by_context,
    split_place_context,
)


class SplitPlaceContextTest(unittest.TestCase):
    def test_splits_on_first_comma(self):
        self.assertEqual(
            split_place_context("Bergen, Noord-Holland"),
            ("Bergen", "Noord-Holland"))

    def test_no_comma_leaves_query_unchanged(self):
        self.assertEqual(split_place_context("Bergen"), ("Bergen", None))

    def test_empty_side_does_not_split(self):
        self.assertEqual(split_place_context("Bergen,"), ("Bergen,", None))
        self.assertEqual(split_place_context(", Zeeland"), (", Zeeland", None))


class AdminFieldMatchTest(unittest.TestCase):
    def test_folded_province_name_matches(self):
        doc = {"admin1_name": "Noord-Holland", "country_code": "NL"}
        self.assertTrue(admin_fields_match_context(doc, "Noord-Holland"))
        self.assertFalse(admin_fields_match_context(doc, "North Holland"))

    def test_country_code_matches(self):
        doc = {"country_code": "NL"}
        self.assertTrue(admin_fields_match_context(doc, "NL"))


class ResolvedContextTest(unittest.TestCase):
    def test_shared_municipality_code_keeps_cross_source_place(self):
        resolved = empty_resolution()
        resolved["admin1_codes"].add("27")
        resolved["admin2_codes"].add("0373")
        geonames = {
            "admin1_code": "07",
            "admin1_name": "North Holland",
            "admin2_code": "0373",
        }
        self.assertTrue(doc_matches_resolved_context(
            geonames, "Noord-Holland", resolved))

    def test_locality_alias_keeps_municipality_peers(self):
        resolved = empty_resolution()
        resolved["admin2_codes"].add("0518")
        palace = {
            "admin1_name": "South Holland",
            "admin2_name": "Gemeente Den Haag",
            "admin2_code": "0518",
        }
        other = {
            "admin1_name": "South Holland",
            "admin2_name": "Rotterdam",
            "admin2_code": "0599",
        }
        self.assertTrue(doc_matches_resolved_context(
            palace, "Den Haag", resolved))
        self.assertFalse(doc_matches_resolved_context(
            other, "Den Haag", resolved))

    def test_filter_expands_peers_that_share_municipality(self):
        cands = {
            "pdok": {"doc": {
                "admin1_code": "27", "admin1_name": "Noord-Holland",
                "admin2_code": "0373"}},
            "geonames": {"doc": {
                "admin1_code": "07", "admin1_name": "North Holland",
                "admin2_code": "0373"}},
            "other": {"doc": {
                "admin1_code": "05", "admin1_name": "Limburg",
                "admin2_code": "0893"}},
        }
        kept = filter_candidates_by_context(cands, "Noord-Holland")
        self.assertEqual(set(kept), {"pdok", "geonames"})
        self.assertTrue(kept["geonames"]["context_match"])


if __name__ == "__main__":
    unittest.main()
