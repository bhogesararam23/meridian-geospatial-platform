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
