"""GEO-0011 M9-G: regional search generations — scope, independent
activation/rollback, overlap guard, federated queries. Real Postgres."""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from db_util import requires_pg, truncate_canonical, fresh_conn  # noqa: E402
from test_search_db import _seed_rich_entity, _build_release  # noqa: E402


@requires_pg
class RegionalGenerationTest(unittest.TestCase):
    def setUp(self):
        self.conn = fresh_conn()
        truncate_canonical(self.conn)
        from meridian.canonical.service import CanonicalService
        from meridian.search.service import SearchService
        self.csvc = CanonicalService(self.conn, actor="test")
        self.csvc.trusted = True
        self.tmp = tempfile.TemporaryDirectory()
        self.conn.commit()

        def place(name, cc, pt, pop, **extra):
            return _seed_rich_entity(
                self.conn, self.csvc, name=name, cls="city", point=pt,
                extra_asserts={"country_code": cc, "feature_class": "P",
                               "feature_code": "PPL", "population": pop,
                               **extra})
        place("Zurich", "CH", (8.54, 47.37), 400000,
              alt_names=[{"name": "Zürich", "lang": "de"}])
        place("Bern", "CH", (7.45, 46.95), 130000)
        place("Tokyo", "JP", (139.69, 35.69), 13000000,
              alt_names=[{"name": "東京", "lang": "ja"}])
        place("Osaka", "JP", (135.50, 34.69), 2700000)
        place("Paris", "FR", (2.35, 48.85), 2100000)
        self.conn.commit()
        self.rel = _build_release(self.conn, self.tmp.name)
        self.conn.commit()
        self.rid = self.rel["release_id"]
        self.s = SearchService(self.conn)

    def tearDown(self):
        self.tmp.cleanup()
        self.conn.close()

    def _gen(self, scope, countries, activate=True):
        gid = self.s.start_generation(self.rid, scope=scope,
                                      countries=countries)
        self.conn.commit()
        self.s.build_generation(gid)
        self.s.validate_generation(gid)
        if activate:
            self.s.activate_generation(gid)
        return gid

    def _docs(self, gid):
        return {r[0] for r in self.conn.execute(
            "SELECT display_name FROM search_documents WHERE"
            " generation_id=%s", (gid,)).fetchall()}

    # ---- scope content + validation ----

    def test_regional_generation_contains_only_its_countries(self):
        ch = self._gen("ch", ["CH"], activate=False)
        jp = self._gen("jp", ["jp"], activate=False)       # case-folded
        self.assertEqual(self._docs(ch), {"Zurich", "Bern"})
        self.assertEqual(self._docs(jp), {"Tokyo", "Osaka"})
        row = self.conn.execute(
            "SELECT scope, scope_countries FROM search_index_generations"
            " WHERE generation_id=%s", (jp,)).fetchone()
        self.assertEqual(row, ("jp", ["JP"]))

    def test_scope_validation(self):
        from meridian.search.index import SearchIndexError
        for scope, ccs in [("x", None), ("x", []), ("x", ["XXX"]),
                           ("x", ["1A"]), ("global", ["CH"]),
                           ("x", ["ZZ"])]:     # no entities in ZZ
            with self.assertRaises(SearchIndexError, msg=(scope, ccs)):
                self.s.start_generation(self.rid, scope=scope,
                                        countries=ccs)
            self.conn.rollback()

    # ---- independent activation / rollback ----

    def test_regions_activate_independently_one_active_per_scope(self):
        ch1 = self._gen("ch", ["CH"])
        jp = self._gen("jp", ["JP"])
        act = {g["scope"] for g in self.s.active_generations()}
        self.assertEqual(act, {"ch", "jp"})
        ch2 = self._gen("ch", ["CH"])             # replaces ch only
        status = dict(self.conn.execute(
            "SELECT generation_id::text, status FROM"
            " search_index_generations").fetchall())
        self.assertEqual(status[ch2], "active")
        self.assertEqual(status[ch1], "retired")
        self.assertEqual(status[jp], "active")     # untouched
        # per-scope rollback
        self.s.activate_generation(ch1)
        status = dict(self.conn.execute(
            "SELECT generation_id::text, status FROM"
            " search_index_generations").fetchall())
        self.assertEqual((status[ch1], status[ch2], status[jp]),
                         ("active", "retired", "active"))

    def test_overlapping_scopes_refused(self):
        from meridian.search.index import SearchIndexError
        self._gen("ch", ["CH"])
        overlap = self._gen("dach", ["CH", "JP"], activate=False)
        with self.assertRaises(SearchIndexError):
            self.s.activate_generation(overlap)
        self.conn.rollback()
        glob = self._gen("global", None, activate=False)
        with self.assertRaises(SearchIndexError):
            self.s.activate_generation(glob)       # global overlaps all
        self.conn.rollback()
        self.assertEqual({g["scope"] for g in self.s.active_generations()},
                         {"ch"})

    def test_db_enforces_single_active_per_scope(self):
        import psycopg
        a = self._gen("ch", ["CH"])
        b = self._gen("ch", ["CH"], activate=False)
        with self.assertRaises(psycopg.errors.UniqueViolation):
            self.conn.execute(
                "UPDATE search_index_generations SET status='active'"
                " WHERE generation_id=%s", (b,))
        self.conn.rollback()
        self.assertTrue(a)

    # ---- federated queries ----

    def test_default_query_federates_across_active_regions(self):
        ch = self._gen("ch", ["CH"])
        jp = self._gen("jp", ["JP"])
        r = self.s.search("Tokyo")
        self.assertEqual(r["results"][0]["name"], "Tokyo")
        self.assertEqual(r["results"][0]["generation_id"], jp)
        self.assertEqual(set(r["generation_ids"]), {ch, jp})
        r = self.s.search("zürich")
        self.assertEqual(r["results"][0]["name"], "Zurich")
        r = self.s.search("東京")
        self.assertEqual(r["results"][0]["name"], "Tokyo")
        a = self.s.autocomplete("to")
        self.assertIn("Tokyo", [x["name"] for x in a["suggestions"]])

    def test_region_param_restricts_and_unknown_region_warns(self):
        self._gen("ch", ["CH"])
        self._gen("jp", ["JP"])
        self.assertEqual(self.s.search("Tokyo", region="ch")["results"], [])
        self.assertEqual(
            self.s.search("Tokyo", region="jp")["results"][0]["name"],
            "Tokyo")
        r = self.s.search("Tokyo", region="atlantis")
        self.assertEqual(r["results"], [])
        self.assertIn("atlantis", r["warnings"][0])

    def test_uncovered_country_is_not_found_not_hallucinated(self):
        self._gen("ch", ["CH"])
        self._gen("jp", ["JP"])
        r = self.s.search("Paris")                  # FR is in no region
        self.assertEqual(r["results"], [])

    def test_federated_reverse_picks_nearest_across_regions(self):
        self._gen("ch", ["CH"])
        self._gen("jp", ["JP"])
        r = self.s.geocode_reverse(35.70, 139.70)
        self.assertEqual(r["results"][0]["name"], "Tokyo")
        r = self.s.geocode_reverse(47.36, 8.55)
        self.assertEqual(r["results"][0]["name"], "Zurich")

    def test_single_active_generation_behaves_like_before(self):
        gid = self._gen("global", None)
        r = self.s.search("Paris")
        self.assertEqual(r["results"][0]["name"], "Paris")
        self.assertEqual(r["generation_id"], gid)
        self.assertNotIn("generation_ids", r)

    def test_no_active_index_still_reports(self):
        r = self.s.search("Paris")
        self.assertEqual(r["results"], [])
        self.assertEqual(r["warnings"], ["no active search index"])


if __name__ == "__main__":
    unittest.main()


@requires_pg
class AutocompleteCandidateSelectionTest(unittest.TestCase):
    """Regression (GEO-0011 M9-G): autocomplete fetched candidates by a
    3-char prefix key, never applied the longer prefix and cut to
    ORDER BY norm LIMIT 400 (alphabetical) — so for a common prefix the
    most prominent match could fall outside the candidate set."""

    def setUp(self):
        self.conn = fresh_conn()
        truncate_canonical(self.conn)
        from meridian.canonical.service import CanonicalService
        from meridian.search.service import SearchService
        self.csvc = CanonicalService(self.conn, actor="test")
        self.csvc.trusted = True
        self.tmp = tempfile.TemporaryDirectory()

        def place(name, pop):
            _seed_rich_entity(
                self.conn, self.csvc, name=name, cls="city",
                point=(139.0 + len(name) / 1000, 35.0),
                extra_asserts={"country_code": "JP", "feature_class": "P",
                               "feature_code": "PPL", "population": pop})
        for i in range(430):                       # alphabetically earlier
            place(f"Shia{i:03d}", 10)
        place("Shibuya", 230000)                   # the prominent one
        place("Shibata", 1000)
        place("Shimizu", 240000)                   # same 3-char key
        self.conn.commit()
        self.rel = _build_release(self.conn, self.tmp.name)
        self.conn.commit()
        self.s = SearchService(self.conn)
        gid = self.s.start_generation(self.rel["release_id"], scope="jp",
                                      countries=["JP"])
        self.conn.commit()
        self.s.build_generation(gid)
        self.s.validate_generation(gid)
        self.s.activate_generation(gid)

    def tearDown(self):
        self.tmp.cleanup()
        self.conn.close()

    def _names(self, q, limit=8):
        return [x["name"] for x in self.s.autocomplete(
            q, limit=limit)["suggestions"]]

    def test_prominent_match_survives_the_candidate_cut(self):
        self.assertEqual(self._names("shib")[0], "Shibuya")

    def test_longer_prefix_narrows_candidates(self):
        got = self._names("shib")
        self.assertTrue(all(n.lower().startswith("shib") for n in got), got)
        self.assertEqual(set(got), {"Shibuya", "Shibata"})

    def test_three_char_prefix_ranks_by_population_not_alphabet(self):
        got = self._names("shi", limit=3)
        self.assertEqual(got[:2], ["Shimizu", "Shibuya"])

    def test_whole_name_survives_the_candidate_cut(self):
        # 430 more populous "Shia..." names share the typed text
        _seed_rich_entity(
            self.conn, self.csvc, name="Shia", cls="city",
            point=(139.9, 35.9), extra_asserts={
                "country_code": "JP", "feature_class": "P",
                "feature_code": "PPL", "population": 5})
        self.conn.commit()
        rel = _build_release(self.conn, self.tmp.name)
        self.conn.commit()
        gid = self.s.start_generation(rel["release_id"], scope="jp",
                                      countries=["JP"])
        self.conn.commit()
        self.s.build_generation(gid)
        self.s.validate_generation(gid)
        self.s.activate_generation(gid)
        self.assertEqual(self._names("Shia")[0], "Shia")

    def test_token_start_matches_are_still_found(self):
        from meridian.search.service import SearchService  # noqa: F401
        # multi-token names: a later token may start with the prefix
        _seed_rich_entity(
            self.conn, self.csvc, name="Kita Shibuya", cls="city",
            point=(139.5, 35.5), extra_asserts={
                "country_code": "JP", "feature_class": "P",
                "feature_code": "PPL", "population": 500})
        self.conn.commit()
        rel = _build_release(self.conn, self.tmp.name)
        self.conn.commit()
        gid = self.s.start_generation(rel["release_id"], scope="jp",
                                      countries=["JP"])
        self.conn.commit()
        self.s.build_generation(gid)
        self.s.validate_generation(gid)
        self.s.activate_generation(gid)
        self.assertIn("Kita Shibuya", self._names("shib", limit=8))


@requires_pg
class AmbiguousGenerationGuardTest(RegionalGenerationTest):
    """Review G2 finding: with several active generations a caller that
    passes no generation_id must not silently get ONE region."""

    def test_unqualified_geocode_with_multiple_active_raises(self):
        from meridian.search import geocode
        from meridian.search.retrieve import AmbiguousGeneration
        self._gen("ch", ["CH"])
        self._gen("jp", ["JP"])
        with self.assertRaises(AmbiguousGeneration):
            geocode.forward_geocode(self.conn, "Tokyo")
        with self.assertRaises(AmbiguousGeneration):
            geocode.autocomplete(self.conn, "to")
        # explicit generation and the service path are unaffected
        gid = self.s.active_generation(scope="jp")["generation_id"]
        self.assertEqual(geocode.forward_geocode(
            self.conn, "Tokyo", generation_id=gid)["results"][0]["name"],
            "Tokyo")
        self.assertEqual(self.s.search("Tokyo")["results"][0]["name"],
                         "Tokyo")

    def test_single_active_generation_still_resolves_implicitly(self):
        from meridian.search import geocode
        self._gen("ch", ["CH"])
        self.assertEqual(geocode.forward_geocode(
            self.conn, "Bern")["results"][0]["name"], "Bern")


@requires_pg
class RetrievalCostBoundsTest(unittest.TestCase):
    """GEO-0011 load benchmark: the prefix path was unbounded and the
    trigram path ran even when an exact name existed."""

    def setUp(self):
        self.conn = fresh_conn()
        truncate_canonical(self.conn)
        from meridian.canonical.service import CanonicalService
        from meridian.search.service import SearchService
        self.csvc = CanonicalService(self.conn, actor="test")
        self.csvc.trusted = True
        self.tmp = tempfile.TemporaryDirectory()

        def place(name, pop):
            _seed_rich_entity(
                self.conn, self.csvc, name=name, cls="city",
                point=(139.0 + len(name) / 1000, 35.0),
                extra_asserts={"country_code": "JP", "feature_class": "P",
                               "feature_code": "PPL", "population": pop})
        for i in range(30):
            place(f"Shia{i:03d}", 10)
        place("Shibuya", 230000)
        place("Shimizu", 240000)
        self.conn.commit()
        rel = _build_release(self.conn, self.tmp.name)
        self.conn.commit()
        s = SearchService(self.conn)
        gid = s.start_generation(rel["release_id"], scope="jp",
                                 countries=["JP"])
        self.conn.commit()
        s.build_generation(gid)
        s.validate_generation(gid)
        s.activate_generation(gid)
        self.gid = gid

    def tearDown(self):
        self.tmp.cleanup()
        self.conn.close()

    def _paths(self, q):
        from meridian.search import retrieve
        res = retrieve.retrieve(self.conn, q, generation_id=self.gid)
        return {c["doc"]["display_name"]: set(c["paths"])
                for c in res["candidates"].values()}

    def test_fuzzy_is_skipped_when_an_exact_match_exists(self):
        got = self._paths("Shibuya")
        self.assertIn("exact", got["Shibuya"])
        self.assertFalse(any("fuzzy" in p for p in got.values()), got)

    def test_fuzzy_still_rescues_typos_without_an_exact_match(self):
        got = self._paths("Shibuia")                # no exact name
        self.assertIn("Shibuya", got)
        self.assertTrue(any("fuzzy" in p for p in got.values()))

    def test_prefix_path_is_bounded_and_keeps_the_prominent_names(self):
        from meridian.search import retrieve
        from unittest import mock
        with mock.patch.object(retrieve, "PREFIX_CANDIDATE_LIMIT", 5):
            got = self._paths("Shi")
        prefix_only = [n for n, p in got.items() if p == {"prefix"}]
        self.assertLessEqual(len(prefix_only), 5)
        # 32 names share the 3-char key; the prominent ones are kept
        self.assertIn("Shimizu", got)
        self.assertIn("Shibuya", got)
        self.assertEqual(self.s_top("Shibuya"), "Shibuya")

    def s_top(self, q):
        from meridian.search.service import SearchService
        return SearchService(self.conn).search(q)["results"][0]["name"]


@requires_pg
class ReverseAcrossAntimeridianTest(unittest.TestCase):
    """The index-friendly envelope prefilter must not lose a neighbour on
    the other side of +/-180 (Taveuni/Fiji-style)."""

    def test_nearest_point_found_across_the_antimeridian(self):
        conn = fresh_conn()
        try:
            truncate_canonical(conn)
            from meridian.canonical.service import CanonicalService
            from meridian.search.service import SearchService
            csvc = CanonicalService(conn, actor="t")
            csvc.trusted = True
            tmp = tempfile.TemporaryDirectory()
            for nm, pt in [("EastSide", (-179.90, -16.8)),
                           ("WestSide", (179.95, -16.7)),
                           ("FarAway", (0.0, 0.0))]:
                _seed_rich_entity(conn, csvc, name=nm, cls="city", point=pt,
                                  extra_asserts={
                                      "country_code": "FJ",
                                      "feature_class": "P",
                                      "feature_code": "PPL",
                                      "population": 100})
            conn.commit()
            rel = _build_release(conn, tmp.name)
            conn.commit()
            s = SearchService(conn)
            gid = s.start_generation(rel["release_id"], scope="fj",
                                     countries=["FJ"])
            conn.commit()
            s.build_generation(gid)
            s.validate_generation(gid)
            s.activate_generation(gid)
            names = [r["name"] for r in s.geocode_reverse(
                -16.75, 179.97, limit=5)["results"]]
            self.assertIn("WestSide", names)
            self.assertIn("EastSide", names)     # ~19 km across +180
            self.assertNotIn("FarAway", names)
            tmp.cleanup()
        finally:
            conn.close()


@requires_pg
class PrefixFilterOrderingTest(unittest.TestCase):
    """Code review finding: the prefix candidate LIMIT must apply AFTER the
    country filter, not before it."""

    def setUp(self):
        self.conn = fresh_conn()
        truncate_canonical(self.conn)
        from meridian.canonical.service import CanonicalService
        from meridian.search.service import SearchService
        csvc = CanonicalService(self.conn, actor="t")
        csvc.trusted = True
        self.tmp = tempfile.TemporaryDirectory()
        for i in range(8):                       # prominent, other country
            _seed_rich_entity(self.conn, csvc, name=f"Shiba{i}", cls="city",
                              point=(139.0 + i / 100, 35.0), extra_asserts={
                                  "country_code": "JP", "feature_class": "P",
                                  "feature_code": "PPL",
                                  "population": 1_000_000 + i})
        _seed_rich_entity(self.conn, csvc, name="Shilo", cls="city",
                          point=(174.0, -41.0), extra_asserts={
                              "country_code": "NZ", "feature_class": "P",
                              "feature_code": "PPL", "population": 10})
        self.conn.commit()
        rel = _build_release(self.conn, self.tmp.name)
        self.conn.commit()
        self.s = SearchService(self.conn)
        gid = self.s.start_generation(rel["release_id"])      # global scope
        self.conn.commit()
        self.s.build_generation(gid)
        self.s.validate_generation(gid)
        self.s.activate_generation(gid)
        self.gid = gid

    def tearDown(self):
        self.tmp.cleanup()
        self.conn.close()

    def test_country_filter_is_applied_before_the_prefix_limit(self):
        from meridian.search import retrieve
        from unittest import mock
        with mock.patch.object(retrieve, "PREFIX_CANDIDATE_LIMIT", 3):
            res = retrieve.retrieve(self.conn, "shi", generation_id=self.gid,
                                    country="NZ")
        got = {c["doc"]["display_name"]: set(c["paths"])
               for c in res["candidates"].values()}
        self.assertEqual(set(got), {"Shilo"})
        # found via the PREFIX path itself, not rescued by fuzzy matching
        self.assertIn("prefix", got["Shilo"])

    def test_feature_type_filter_is_applied_before_the_prefix_limit(self):
        from meridian.search import retrieve
        from unittest import mock
        with mock.patch.object(retrieve, "PREFIX_CANDIDATE_LIMIT", 3):
            res = retrieve.retrieve(self.conn, "shi", generation_id=self.gid,
                                    feature_types=["poi"])
        self.assertEqual(res["candidates"], {})      # none are POIs

    def test_autocomplete_country_filter_precedes_the_limit(self):
        from meridian.search import geocode
        from unittest import mock
        with mock.patch.object(geocode, "AUTOCOMPLETE_CANDIDATE_LIMIT", 3):
            got = geocode.autocomplete(
                self.conn, "shi", generation_id=self.gid, country="NZ",
                limit=3)["suggestions"]
        self.assertEqual([x["name"] for x in got], ["Shilo"])


@requires_pg
class FederatedWarningsTest(RegionalGenerationTest):
    """Code review finding: per-region 'no candidates' warnings must not
    leak into a federated response that has a good result."""

    def test_no_spurious_warnings_when_some_region_matches(self):
        self._gen("ch", ["CH"])
        self._gen("jp", ["JP"])
        r = self.s.search("Tokyo")
        self.assertEqual(r["results"][0]["name"], "Tokyo")
        self.assertNotIn("no candidates matched", r["warnings"])

    def test_warning_kept_when_every_region_is_empty(self):
        self._gen("ch", ["CH"])
        self._gen("jp", ["JP"])
        r = self.s.search("Atlantis")
        self.assertEqual(r["results"], [])
        self.assertIn("no candidates matched", r["warnings"])

    def test_low_confidence_warning_follows_the_merged_top_result(self):
        self._gen("ch", ["CH"])
        self._gen("jp", ["JP"])
        r = self.s.search("Tokyo")
        self.assertNotIn("top match is low-confidence", r["warnings"])


@requires_pg
class RetireGenerationTest(RegionalGenerationTest):
    """Review finding: a supported way to retire a generation."""

    def test_retire_global_so_regions_can_activate(self):
        from meridian.search.index import SearchIndexError
        glob = self._gen("global", None)
        ch = self._gen("ch", ["CH"], activate=False)
        with self.assertRaises(SearchIndexError):
            self.s.activate_generation(ch)             # overlaps global
        self.conn.rollback()
        self._gen("jp", ["JP"], activate=False)
        # global is the ONLY active one -> refused without force
        with self.assertRaises(SearchIndexError):
            self.s.retire_generation(glob)
        self.conn.rollback()
        res = self.s.retire_generation(glob, force=True)
        self.assertEqual(res["status"], "retired")
        self.s.activate_generation(ch)                 # now allowed
        self.assertEqual({g["scope"] for g in self.s.active_generations()},
                         {"ch"})

    def test_retire_refuses_non_active_and_unknown(self):
        from meridian.search.index import SearchIndexError
        ch = self._gen("ch", ["CH"], activate=False)
        with self.assertRaises(SearchIndexError):
            self.s.retire_generation(ch)               # building/validating
        self.conn.rollback()
        with self.assertRaises(SearchIndexError):
            self.s.retire_generation("00000000-0000-0000-0000-000000000000")

    def test_retire_one_of_several_needs_no_force_and_is_reversible(self):
        ch = self._gen("ch", ["CH"])
        jp = self._gen("jp", ["JP"])
        res = self.s.retire_generation(jp)
        self.assertEqual(res["remaining_active"], 1)
        self.assertEqual(self.s.search("Tokyo")["results"], [])
        self.s.activate_generation(jp)                 # rollback
        self.assertEqual(self.s.search("Tokyo")["results"][0]["name"],
                         "Tokyo")
        self.assertTrue(ch)
