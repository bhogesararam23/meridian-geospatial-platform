"""GEO-0011 M9-G: ranking feature prior (ranking 1.1). Pure unit tests."""
import unittest

from meridian.search import rank


def _cand(name, ftype, pop, kind="alt", matched=None):
    from meridian.search import normalize as nz
    nm = matched or name
    return {"doc": {"entity_id": name, "public_id": "p:" + name,
                    "display_name": name, "feature_type": ftype,
                    "population": pop, "point": None, "bbox": None,
                    "country_code": "CH"},
            "names": [{"name": nm, "norm": nz.normalize_text(nm),
                       "fold": nz.fold_text(nm), "roman": None,
                       "kind": kind, "lang": "und", "script": "latn"}]}


class FeaturePriorTest(unittest.TestCase):
    def _top(self, cands, q):
        return rank.rank_candidates(cands, q)[0]["doc"]["display_name"]

    def test_city_beats_larger_region_on_shared_alt_name(self):
        cands = {"a": _cand("Kanton Luzern", "region", 416347,
                            matched="Lucerne"),
                 "b": _cand("Luzern", "locality", 81691, matched="Lucerne")}
        self.assertEqual(self._top(cands, "Lucerne"), "Luzern")

    def test_prior_does_not_override_a_query_that_names_the_region(self):
        cands = {"a": _cand("Kanton Luzern", "region", 416347,
                            kind="primary"),
                 "b": _cand("Luzern", "locality", 81691, kind="primary")}
        self.assertEqual(self._top(cands, "Kanton Luzern"),
                         "Kanton Luzern")

    def test_prior_needs_an_exact_name_match(self):
        cands = {"a": _cand("Luzernberg", "locality", 10, kind="primary")}
        r = rank.rank_candidates(cands, "Luzer")[0]
        self.assertNotIn("feature_prior", r["signals"])

    def test_prior_is_recorded_in_signals_and_bounded(self):
        cands = {"b": _cand("Luzern", "locality", 81691, matched="Lucerne")}
        r = rank.rank_candidates(cands, "Lucerne")[0]
        self.assertEqual(r["signals"]["feature_prior"],
                         rank.WEIGHTS["feature_prior"])
        # the prior must stay small relative to name-match tiers so it
        # only breaks near-ties (primary 100 vs alt 80 = 20 apart)
        self.assertLess(rank.WEIGHTS["feature_prior"], 20)

    def test_equal_type_still_decided_by_population(self):
        cands = {"a": _cand("Kleinstadt", "locality", 5, matched="Same"),
                 "b": _cand("Grossstadt", "locality", 500000,
                            matched="Same")}
        self.assertEqual(self._top(cands, "Same"), "Grossstadt")


if __name__ == "__main__":
    unittest.main()


class LikeEscapeTest(unittest.TestCase):
    def test_wildcards_and_backslash_are_literal(self):
        from meridian.search.geocode import _escape_like
        self.assertEqual(_escape_like("a%b_c\\d"), "a\\%b\\_c\\\\d")
        self.assertEqual(_escape_like("plain text"), "plain text")
