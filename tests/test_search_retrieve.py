"""Prefix-match helpers for search retrieval. Pure unit tests, no DB."""
import unittest

from meridian.search.retrieve import escape_like, name_matches_query_prefix
from meridian.search import normalize as nz


class QueryPrefixMatchTest(unittest.TestCase):
    def test_full_query_prefix_rejects_shared_short_token(self):
        q = nz.normalize_text("Den Haag")
        self.assertFalse(name_matches_query_prefix(
            nz.normalize_text("Alphen aan den Rijn"), q))
        self.assertFalse(name_matches_query_prefix(
            nz.normalize_text("Capelle aan den IJssel"), q))
        self.assertFalse(name_matches_query_prefix(
            nz.normalize_text("Den Helder"), q))

    def test_name_or_later_token_prefix_still_matches(self):
        self.assertTrue(name_matches_query_prefix(
            nz.normalize_text("Den Helder"), nz.normalize_text("Den Hel")))
        self.assertTrue(name_matches_query_prefix(
            nz.normalize_text("Kita Shibuya"), nz.normalize_text("shib")))
        self.assertTrue(name_matches_query_prefix(
            nz.normalize_text("Alphen aan den Rijn"),
            nz.normalize_text("den rijn")))

    def test_empty_inputs_do_not_match(self):
        self.assertFalse(name_matches_query_prefix("", "den"))
        self.assertFalse(name_matches_query_prefix("den helder", ""))

    def test_like_wildcards_are_escaped(self):
        self.assertEqual(escape_like("a%b_c\\d"), "a\\%b\\_c\\\\d")


if __name__ == "__main__":
    unittest.main()
