"""GEO-0011 M9-G: ranking feature prior (ranking 1.1). Pure unit tests.

GEO-0015 ranking 1.2: multi-token queries must not treat a shared short
token as a match. These tests use official Dutch municipality name
strings as ranker fixtures; they do not attach invented aliases.
"""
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


class SuggestionOrderTest(unittest.TestCase):
    """Order of the autocomplete list (no database)."""

    def _order(self, typed, *rows):
        from meridian.search.normalize import normalize_text
        from meridian.search.rank import suggestion_order
        q = normalize_text(typed)
        return [r[0] for r in sorted(
            rows, key=lambda r: suggestion_order(q, {
                "name": r[1], "feature_type": r[2], "population": r[3],
                "matched_on": r[4] if len(r) > 4 else "primary"}))]

    def test_city_leads_when_its_whole_name_is_typed(self):
        self.assertEqual(self._order(
            "القاهرة",
            ("metro", "القاهرة الكبرى", "natural", 20000000),
            ("governorate", "القاهرة", "region", 10203693),
            ("city", "القاهرة", "locality", 9606916)),
            ["city", "governorate", "metro"])

    def test_hamlet_does_not_beat_the_city_being_typed(self):
        self.assertEqual(self._order(
            "Osa", ("hamlet", "Osa", "locality", None),
            ("village", "Osa", "locality", 900),
            ("city", "Osaka", "locality", 2753862))[0], "city")

    def test_three_letter_alias_is_not_a_whole_name(self):
        rows = (("coded", "SEN", "locality", 200000, "alt"),
                ("city", "Sendai", "locality", 1000000))
        self.assertEqual(self._order("sen", *rows)[0], "city")
        # a short name in another script is a real name
        self.assertEqual(self._order(
            "東京", ("ward", "東京都中央区", "region", 20000000, "alt"),
            ("city", "東京", "locality", 9733276, "alt"))[0], "city")

    def test_large_area_beats_a_village_with_its_name(self):
        self.assertEqual(self._order(
            "Zeeland", ("village", "Zeeland", "locality", 3000),
            ("province", "Zeeland", "region", 383000))[0], "province")

    def test_name_start_beats_a_later_word_and_forms_are_normalised(self):
        import unicodedata
        typed = unicodedata.normalize("NFD", "Hà N")
        self.assertEqual(self._order(
            typed, ("later", "Bắc Hà Nội", "locality", 9000000),
            ("start", "Hà Nội", "locality", 10)), ["start", "later"])


class UnpopulatedHomonymTest(unittest.TestCase):
    """Ranking 1.5. Names here are invented; no evaluation case is reused."""

    def _rank(self, *cands, **kw):
        docs = {str(i): c for i, c in enumerate(cands)}
        return rank.rank_candidates(docs, "Oldname", **kw)

    def _city(self, pop=900_000, country="CH"):
        c = _cand("Granville", "locality", pop, matched="Oldname")
        c["doc"]["country_code"] = country
        return c

    def test_city_alias_beats_unpopulated_place_and_poi(self):
        for ftype in ("locality", "neighbourhood", "poi"):
            for pop in (None, 0):
                hits = self._rank(_cand("Oldname", ftype, pop, kind="primary"),
                                  self._city())
                self.assertEqual(hits[0]["doc"]["display_name"], "Granville")
                # 20 = primary over alt; 5 = the populated-place prior
                self.assertEqual(
                    hits[1]["signals"]["unpopulated_homonym"],
                    -20.0 if ftype == "poi" else -25.0)
                self.assertAlmostEqual(
                    hits[1]["score"], sum(hits[1]["signals"].values()))

    def test_recorded_population_keeps_the_primary_first(self):
        hits = self._rank(_cand("Oldname", "locality", 40, kind="primary"),
                          self._city())
        self.assertEqual(hits[0]["doc"]["display_name"], "Oldname")
        self.assertNotIn("unpopulated_homonym", hits[0]["signals"])

    def test_small_or_foreign_alias_does_not_demote(self):
        home = _cand("Oldname", "locality", None, kind="primary")
        for city in (self._city(pop=99_999), self._city(country="FR"),
                     self._city(country=None)):
            hits = self._rank(home, city)
            self.assertEqual(hits[0]["doc"]["display_name"], "Oldname")

    def test_natural_and_admin_features_keep_their_name(self):
        for ftype in ("natural", "water", "region", "country"):
            hits = self._rank(_cand("Oldname", ftype, None, kind="primary"),
                              self._city())
            self.assertEqual(hits[0]["doc"]["display_name"], "Oldname")

    def test_order_stands_when_another_unpopulated_feature_would_win(self):
        hits = self._rank(_cand("Oldname", "locality", None, kind="primary"),
                          _cand("Oldname", "natural", None, kind="primary"),
                          self._city())
        self.assertEqual(hits[0]["doc"]["feature_type"], "locality")
        self.assertNotIn("unpopulated_homonym", hits[0]["signals"])

    def test_unpopulated_alias_does_not_outrank_a_populous_region(self):
        region = _cand("Oldname Province", "region", 1_200_000,
                       matched="Oldname")
        hits = self._rank(
            _cand("Oldname", "locality", None, kind="primary"),
            _cand("Oldname Three", "locality", None, matched="Oldname"),
            region)
        self.assertEqual(hits[0]["doc"]["display_name"], "Oldname Province")

    def test_nearby_homonym_still_wins_with_proximity(self):
        home = _cand("Oldname", "locality", None, kind="primary")
        home["doc"]["point"] = (8.0, 47.0)
        city = self._city()
        city["doc"]["point"] = (8.0, 41.0)
        hits = self._rank(home, city, proximity=(8.0, 47.0))
        self.assertEqual(hits[0]["doc"]["display_name"], "Oldname")


if __name__ == "__main__":
    unittest.main()


class LikeEscapeTest(unittest.TestCase):
    def test_wildcards_and_backslash_are_literal(self):
        from meridian.search.geocode import _escape_like
        self.assertEqual(_escape_like("a%b_c\\d"), "a\\%b\\_c\\\\d")
        self.assertEqual(_escape_like("plain text"), "plain text")


class NearbyBoxesTest(unittest.TestCase):
    """The envelope prefilter must never exclude a point the exact
    ST_DWithin would accept (antimeridian, poles, high latitude)."""

    def _contains(self, boxes, lon, lat):
        return any(w <= lon <= e and s <= lat <= n for w, s, e, n in boxes)

    def test_contains_all_points_within_radius_everywhere(self):
        import math
        from meridian.search.geocode import _nearby_boxes
        from meridian.search.rank import _haversine_m
        m = 100_000
        for lon0, lat0 in [(0, 0), (139.7, 35.7), (179.95, -17.0),
                           (-179.9, 65.0), (10, 86.0), (30, -89.0),
                           (0, 89.99), (-179.99, 0.0)]:
            boxes = _nearby_boxes(lon0, lat0, m)
            self.assertTrue(1 <= len(boxes) <= 2)
            for brg in range(0, 360, 15):
                for frac in (0.2, 0.6, 0.999):
                    d = m * frac / 6_371_000.0
                    la0, lo0 = math.radians(lat0), math.radians(lon0)
                    b = math.radians(brg)
                    la1 = math.asin(math.sin(la0) * math.cos(d) +
                                    math.cos(la0) * math.sin(d) * math.cos(b))
                    lo1 = lo0 + math.atan2(
                        math.sin(b) * math.sin(d) * math.cos(la0),
                        math.cos(d) - math.sin(la0) * math.sin(la1))
                    lon1 = (math.degrees(lo1) + 540) % 360 - 180
                    lat1 = math.degrees(la1)
                    self.assertLessEqual(
                        _haversine_m(lon0, lat0, lon1, lat1), m * 1.001)
                    self.assertTrue(self._contains(boxes, lon1, lat1),
                                    (lon0, lat0, brg, frac, lon1, lat1))

    def test_antimeridian_splits_into_two_boxes(self):
        from meridian.search.geocode import _nearby_boxes
        boxes = _nearby_boxes(179.95, -17.0, 100_000)
        self.assertEqual(len(boxes), 2)
        self.assertEqual(boxes[0][2], 180.0)
        self.assertEqual(boxes[1][0], -180.0)

    def test_polar_cap_degrades_to_full_longitude_band(self):
        from meridian.search.geocode import _nearby_boxes
        self.assertEqual(_nearby_boxes(10, 89.99, 100_000)[0][:3:2],
                         (-180.0, 180.0))


def _nl_cand(name, ftype="region", kind="primary"):
    from meridian.search import normalize as nz
    return {"doc": {"entity_id": name, "public_id": "p:" + name,
                    "display_name": name, "feature_type": ftype,
                    "population": None, "point": None, "bbox": None,
                    "country_code": "NLD"},
            "names": [{"name": name, "norm": nz.normalize_text(name),
                       "fold": nz.fold_text(name), "roman": None,
                       "kind": kind, "lang": "und", "script": "latn"}]}


class MultiTokenShortOverlapTest(unittest.TestCase):
    """Shared short tokens such as 'den' must not match a longer query."""

    incidental = (
        "Alphen aan den Rijn",
        "Capelle aan den IJssel",
        "Krimpen aan den IJssel",
        "Nieuwerkerk aan den IJssel",
    )

    def _cands(self, *names):
        return {str(i): _nl_cand(n) for i, n in enumerate(names)}

    def test_den_haag_does_not_return_incidental_den_token_names(self):
        cands = self._cands("'s-Gravenhage", "Den Helder", *self.incidental)
        ranked = rank.rank_candidates(cands, "Den Haag", country="NLD")
        names = [r["doc"]["display_name"] for r in ranked]
        self.assertEqual(names, [])

    def test_the_hague_does_not_match_dutch_official_names(self):
        cands = self._cands("'s-Gravenhage", "Den Helder", *self.incidental)
        ranked = rank.rank_candidates(cands, "The Hague", country="NLD")
        self.assertEqual(ranked, [])

    def test_s_gravenhage_exact_still_ranks_first(self):
        cands = self._cands("'s-Gravenhage", "Den Helder", *self.incidental)
        ranked = rank.rank_candidates(cands, "'s-Gravenhage")
        self.assertEqual(ranked[0]["doc"]["display_name"], "'s-Gravenhage")
        self.assertIn("exact_name", ranked[0]["signals"])
        self.assertGreaterEqual(ranked[0]["score"], rank.CONFIDENT_SCORE)

    def test_exact_den_helder_stays_ahead_and_drops_den_only_overlap(self):
        cands = self._cands("Den Helder", *self.incidental)
        ranked = rank.rank_candidates(cands, "Den Helder")
        names = [r["doc"]["display_name"] for r in ranked]
        self.assertEqual(names[0], "Den Helder")
        self.assertEqual(names, ["Den Helder"])

    def test_incomplete_prefix_still_matches_den_helder(self):
        cands = self._cands("Den Helder", *self.incidental)
        ranked = rank.rank_candidates(cands, "Den Hel")
        self.assertEqual(ranked[0]["doc"]["display_name"], "Den Helder")
        self.assertIn("prefix_match", ranked[0]["signals"])

    def test_single_token_den_still_matches_names_containing_den(self):
        cands = self._cands("Den Helder", "Alphen aan den Rijn")
        ranked = rank.rank_candidates(cands, "den")
        names = {r["doc"]["display_name"] for r in ranked}
        self.assertEqual(names, {"Den Helder", "Alphen aan den Rijn"})

    def test_full_token_coverage_outranks_partial_distinctive_overlap(self):
        cands = {
            "full": _nl_cand("New York", ftype="locality"),
            "partial": _nl_cand("York", ftype="locality"),
        }
        ranked = rank.rank_candidates(cands, "New York City")
        self.assertEqual(ranked[0]["doc"]["display_name"], "New York")
        self.assertTrue(any(r["doc"]["display_name"] == "York"
                            for r in ranked))

    def test_country_context_cannot_rescue_short_token_overlap(self):
        cands = self._cands("Alphen aan den Rijn")
        ranked = rank.rank_candidates(
            cands, "Den Haag", country="NLD")
        self.assertEqual(ranked, [])

    def test_distinctive_token_helper(self):
        self.assertEqual(rank.distinctive_tokens({"den", "haag"}), {"haag"})
        self.assertEqual(rank.distinctive_tokens({"den", "aan"}),
                         {"den", "aan"})

    def test_all_distinctive_query_drops_partial_name_overlap(self):
        """Live NL eval: 'Atlantis Prime' returned a POI named Atlantis."""
        cands = {
            "poi": _nl_cand("Atlantis", ftype="poi"),
            "full": _nl_cand("Atlantis Prime", ftype="poi"),
        }
        ranked = rank.rank_candidates(cands, "Atlantis Prime")
        names = [r["doc"]["display_name"] for r in ranked]
        self.assertEqual(names, ["Atlantis Prime"])
        self.assertNotIn("Atlantis", names)


def _nl_place(name, admin1, admin2=None, admin1_code=None, admin2_code=None):
    cand = _nl_cand(name, ftype="locality")
    cand["doc"]["admin1_name"] = admin1
    cand["doc"]["admin2_name"] = admin2
    cand["doc"]["admin1_code"] = admin1_code
    cand["doc"]["admin2_code"] = admin2_code
    cand["doc"]["country_code"] = "NL"
    return cand


class CommaAdminContextTest(unittest.TestCase):
    """Ranking 1.4: comma qualifiers disambiguate homonyms."""

    def test_comma_context_keeps_matching_province_only(self):
        cands = {
            "nh": _nl_place("Bergen", "North Holland", "Gemeente Bergen",
                            "07", "0373"),
            "li": _nl_place("Bergen", "Limburg", "Gemeente Bergen",
                            "05", "0893"),
        }
        cands["nh"]["context_match"] = True
        ranked = rank.rank_candidates(
            cands, "Bergen, Noord-Holland", country="NL")
        names = [(r["doc"]["admin1_name"], r["doc"]["display_name"])
                 for r in ranked]
        self.assertEqual(names, [("North Holland", "Bergen")])
        self.assertIn("admin1_match", ranked[0]["signals"])

    def test_comma_context_without_match_returns_empty(self):
        cands = {
            "li": _nl_place("Bergen", "Limburg", "Gemeente Bergen",
                            "05", "0893"),
        }
        ranked = rank.rank_candidates(
            cands, "Bergen, Noord-Holland", country="NL")
        self.assertEqual(ranked, [])

    def test_unqualified_homonym_query_still_returns_both(self):
        cands = {
            "nh": _nl_place("Bergen", "North Holland"),
            "li": _nl_place("Bergen", "Limburg"),
        }
        ranked = rank.rank_candidates(cands, "Bergen", country="NL")
        self.assertEqual(len(ranked), 2)

    def test_admin_context_does_not_keep_unrelated_prefix_neighbours(self):
        cands = {
            "hit": _nl_place("Bergen", "North Holland", "Gemeente Bergen",
                             "07", "0373"),
            "neighbour": _nl_place("Beverwijk", "North Holland",
                                   "Gemeente Beverwijk", "07", "0375"),
        }
        cands["hit"]["context_match"] = True
        cands["neighbour"]["context_match"] = True
        ranked = rank.rank_candidates(
            cands, "Bergen, Noord-Holland", country="NL")
        names = [r["doc"]["display_name"] for r in ranked]
        self.assertEqual(names, ["Bergen"])
