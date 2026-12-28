#!/usr/bin/env python3
"""GEO-0007 D-K/L: search index lifecycle + query tests — real Postgres.

Seeds a small canonical world (countries as polygons/points, a locality,
an entity with multilingual alt names), builds a release, then exercises
the full generation lifecycle and every query surface: forward,
structured, reverse, autocomplete. Also covers the search_index
workflow pipeline end-to-end through real workers.
"""
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from db_util import requires_pg, truncate_canonical, fresh_conn  # noqa: E402
from test_release_db import _seed_source_record  # noqa: E402


def _seed_rich_entity(conn, svc, *, name, cls="city", point=None,
                      polygon=None, extra_asserts=None,
                      licence_domains=("open",)):
    """Entity + name + optional rich assertions + geometry + provenance."""
    from meridian.canonical import ids
    from meridian.canonical.geometry import GeometryInput
    eid = str(uuid.uuid4())
    conn.execute(
        "INSERT INTO entities (entity_id, entity_class, public_id,"
        " licence_domains) VALUES (%s,%s,%s,%s)",
        (eid, cls, ids.public_id(eid), list(licence_domains)))
    svc.record_assertion("entity", eid, "name", value=name,
                         licence_domains=list(licence_domains))
    for pred, val in (extra_asserts or {}).items():
        svc.record_assertion("entity", eid, pred, value=val,
                             licence_domains=list(licence_domains))
    srid = _seed_source_record(conn)
    conn.execute(
        "INSERT INTO provenance_links (from_type, from_id, to_type, to_id,"
        " relation) VALUES ('source_record', %s, 'entity', %s,"
        " 'derived_from') ON CONFLICT DO NOTHING", (srid, eid))
    if point:
        svc.add_geometry_version(
            eid, GeometryInput(
                payload={"type": "Point",
                         "coordinates": list(point)},
                payload_format="geojson", source_crs="EPSG:4326",
                axis_order="lon_lat"), licence_domains=list(licence_domains))
    if polygon:
        svc.add_geometry_version(
            eid, GeometryInput(
                payload={"type": "Polygon",
                         "coordinates": [polygon]},
                payload_format="geojson", source_crs="EPSG:4326",
                axis_order="lon_lat"), licence_domains=list(licence_domains))
    return eid


def _build_release(conn, tmpdir):
    from meridian.release.engine import ReleaseService
    rs = ReleaseService(conn, actor="test/release")
    return rs.build({}, Path(tmpdir) / "rel", formats=["geojson"])


@requires_pg
class SearchLifecycleTest(unittest.TestCase):
    """Generation build -> validate -> activate -> query -> swap -> rollback."""

    def setUp(self):
        self.conn = fresh_conn()
        truncate_canonical(self.conn)
        from meridian.canonical.service import CanonicalService
        self.svc = CanonicalService(self.conn, actor="test")
        self.svc.trusted = True
        self.tmp = tempfile.TemporaryDirectory()
        # a polygon "country" so reverse geocoding has a container
        # (GeoJSON Polygon coordinates = list of linear rings)
        self.conn.commit()
        self._seed_world()
        self.rel = _build_release(self.conn, self.tmp.name)
        self.conn.commit()
        from meridian.search.service import SearchService
        self.search = SearchService(self.conn)

    def tearDown(self):
        self.tmp.cleanup()
        self.conn.close()

    def _seed_world(self):
        # country polygon covering roughly France
        fr_ring = [[-5.0, 41.0], [8.0, 41.0], [8.0, 51.5],
                   [-5.0, 51.5], [-5.0, 41.0]]
        _seed_rich_entity(
            self.conn, self.svc, name="France", cls="country",
            polygon=fr_ring, point=(2.35, 46.6),
            extra_asserts={
                "country_code": "FRA",
                "feature_class": "A", "feature_code": "ADM0",
                "population": 67000000,
                "name:fr": "France",
                "alt_names": [{"name": "Frankreich", "lang": "de"},
                              {"name": "Francia", "lang": "es"}],
                "ascii_name": "France"})
        # a city inside it
        _seed_rich_entity(
            self.conn, self.svc, name="Lyon", cls="city",
            point=(4.83, 45.76),
            extra_asserts={
                "country_code": "FRA", "admin1_code": "ARA",
                "admin1_name": "Auvergne-Rhone-Alpes",
                "locality": "Lyon",
                "feature_class": "P", "feature_code": "PPLC",
                "population": 520000,
                "name:fr": "Lyon"})
        # a cyrillic-named place for romanization coverage
        _seed_rich_entity(
            self.conn, self.svc, name="Москва", cls="city",
            point=(37.62, 55.75),
            extra_asserts={
                "country_code": "RUS",
                "feature_class": "P", "feature_code": "PPLC",
                "population": 12000000})

    # ------------------------------------------------ lifecycle

    def _gen(self):
        gid = self.search.start_generation(self.rel["release_id"])
        self.conn.commit()
        return gid

    def test_build_validate_activate(self):
        gid = self._gen()
        stats = self.search.build_generation(gid)
        self.assertGreater(stats["docs"], 0)
        self.assertGreater(stats["names"], stats["docs"])
        checks = self.search.validate_generation(gid)
        self.assertTrue(checks["ok"], checks)
        self.search.activate_generation(gid)
        active = self.search.active_generation()
        self.assertEqual(active["generation_id"], gid)
        self.assertEqual(active["doc_count"], stats["docs"])

    def test_prefix_inserts_are_batched_per_name(self):
        gid = self._gen()
        counted = {"n": 0}
        real = self.conn.execute

        def wrapped(sql, params=None):
            text = sql if isinstance(sql, str) else str(sql)
            if "INSERT INTO search_name_prefixes" in text:
                counted["n"] += 1
            if params is None:
                return real(sql)
            return real(sql, params)

        self.conn.execute = wrapped  # type: ignore[method-assign]
        try:
            stats = self.search.build_generation(gid)
        finally:
            self.conn.execute = real  # type: ignore[method-assign]
        prefixes = self.conn.execute(
            "SELECT count(*) FROM search_name_prefixes"
            " WHERE generation_id=%s", (gid,)).fetchone()[0]
        self.assertGreater(stats["names"], 0)
        self.assertGreater(prefixes, stats["names"])
        # the whole build fits one checkpoint, so exactly one statement
        self.assertEqual(counted["n"], 1)

    def test_checkpoint_never_commits_a_doc_without_sources_or_prefixes(self):
        from meridian.search import index as search_index
        gid = self._gen()
        real_commit = self.conn.commit
        checkpoints = []

        def commit():
            checkpoints.append(self.conn.execute(
                "SELECT count(DISTINCT d.doc_id),"
                " count(DISTINCT s.doc_id), count(DISTINCT p.doc_id)"
                " FROM search_documents d"
                " JOIN search_names n ON n.doc_id=d.doc_id"
                " LEFT JOIN search_document_sources s ON s.doc_id=d.doc_id"
                " LEFT JOIN (SELECT n2.doc_id FROM search_name_prefixes sp"
                "  JOIN search_names n2 ON n2.name_id=sp.name_id) p"
                "  ON p.doc_id=d.doc_id"
                " WHERE d.generation_id=%s", (gid,)).fetchone())
            real_commit()

        self.conn.commit = commit  # type: ignore[method-assign]
        try:
            with patch.object(search_index, "BATCH", 2):
                stats = self.search.build_generation(gid)
        finally:
            self.conn.commit = real_commit  # type: ignore[method-assign]
        self.assertGreaterEqual(len(checkpoints), 2)
        for named, sourced, prefixed in checkpoints:
            self.assertEqual((sourced, prefixed), (named, named))
        self.assertEqual(checkpoints[-1][0], stats["docs"])

    def test_name_inserts_are_batched_per_doc(self):
        gid = self._gen()
        counted = {"n": 0}
        real = self.conn.execute

        def wrapped(sql, params=None):
            text = sql if isinstance(sql, str) else str(sql)
            if "INSERT INTO search_names" in text:
                counted["n"] += 1
            if params is None:
                return real(sql)
            return real(sql, params)

        self.conn.execute = wrapped  # type: ignore[method-assign]
        try:
            stats = self.search.build_generation(gid)
        finally:
            self.conn.execute = real  # type: ignore[method-assign]
        self.assertGreater(stats["names"], stats["docs"])
        self.assertEqual(counted["n"], stats["docs"])

    def test_build_is_idempotent(self):
        gid = self._gen()
        s1 = self.search.build_generation(gid)
        self.search.build_generation(gid)
        # second pass: docs already exist -> ON CONFLICT skips; counts
        # reflect newly inserted rows only, never duplicates
        rows = self.conn.execute(
            "SELECT count(*) FROM search_documents"
            " WHERE generation_id=%s", (gid,)).fetchone()[0]
        self.assertEqual(rows, s1["docs"])
        names = self.conn.execute(
            "SELECT count(*) FROM search_names"
            " WHERE generation_id=%s", (gid,)).fetchone()[0]
        self.assertEqual(names, s1["names"])

    def test_resume_skips_complete_documents(self):
        gid = self._gen()
        first = self.search.build_generation(gid)
        counted = {"docs": 0, "names": 0}
        real = self.conn.execute

        def wrapped(sql, params=None):
            text = sql if isinstance(sql, str) else str(sql)
            if "INSERT INTO search_documents" in text:
                counted["docs"] += 1
            if "INSERT INTO search_names" in text:
                counted["names"] += 1
            if params is None:
                return real(sql)
            return real(sql, params)

        self.conn.execute = wrapped  # type: ignore[method-assign]
        try:
            second = self.search.build_generation(gid)
        finally:
            self.conn.execute = real  # type: ignore[method-assign]
        self.assertEqual(counted["docs"], 0)
        self.assertEqual(counted["names"], 0)
        self.assertEqual(second["docs"], first["docs"])
        self.assertEqual(second["names"], first["names"])
        self.assertEqual(second["resumed"], first["docs"])
        stored = self.conn.execute(
            "SELECT doc_count, name_count FROM search_index_generations"
            " WHERE generation_id=%s", (gid,)).fetchone()
        self.assertEqual(stored[0], first["docs"])
        self.assertEqual(stored[1], first["names"])

    def test_activate_requires_validation(self):
        gid = self._gen()
        self.search.build_generation(gid)
        # never validated -> activate re-validates and passes anyway
        # (validate is called inside activate); instead test failed gate:
        # an empty generation cannot be created, so test bad status:
        self.conn.execute(
            "UPDATE search_index_generations SET status='failed'"
            " WHERE generation_id=%s", (gid,))
        self.conn.commit()
        from meridian.search.index import SearchIndexError
        with self.assertRaises(SearchIndexError):
            self.search.activate_generation(gid)

    def test_single_active_generation(self):
        gid1 = self._gen()
        self.search.build_generation(gid1)
        self.search.validate_generation(gid1)
        self.search.activate_generation(gid1)
        # second generation for the same release
        gid2 = self._gen()
        self.search.build_generation(gid2)
        self.search.validate_generation(gid2)
        self.search.activate_generation(gid2)
        # gen1 retired, gen2 active — never two actives
        st = dict(self.conn.execute(
            "SELECT generation_id::text, status FROM"
            " search_index_generations").fetchall())
        self.assertEqual(st[gid1], "retired")
        self.assertEqual(st[gid2], "active")
        # rollback: re-activate the retired generation
        self.search.activate_generation(gid1)
        st = dict(self.conn.execute(
            "SELECT generation_id::text, status FROM"
            " search_index_generations").fetchall())
        self.assertEqual(st[gid1], "active")
        self.assertEqual(st[gid2], "retired")

    # ------------------------------------------------ queries

    def _active(self):
        gid = self._gen()
        self.search.build_generation(gid)
        self.search.validate_generation(gid)
        self.search.activate_generation(gid)
        return gid

    def test_forward_exact_and_alt_names(self):
        self._active()
        r = self.search.search("France", limit=5)
        self.assertTrue(r["results"])
        top = r["results"][0]
        self.assertEqual(top["name"], "France")
        self.assertEqual(top["feature_type"], "country")
        # German alt name finds the same entity
        r2 = self.search.search("Frankreich", limit=5)
        self.assertTrue(any(x["entity_id"] == top["entity_id"]
                            for x in r2["results"]))

    def test_forward_case_and_fold(self):
        self._active()
        r = self.search.search("france", limit=3)
        self.assertTrue(r["results"])
        # fold fallback: 'Zurich'-style accent-free query
        r2 = self.search.search("lyon", limit=3)
        self.assertTrue(any(x["name"] == "Lyon" for x in r2["results"]))

    def test_forward_country_filter(self):
        self._active()
        r = self.search.search("lyon", country="FRA", limit=5)
        self.assertTrue(r["results"])
        self.assertTrue(all(x["country_code"] == "FRA"
                            for x in r["results"]))
        r2 = self.search.search("lyon", country="USA", limit=5)
        self.assertFalse(r2["results"])

    def test_forward_comma_admin_context(self):
        self._active()
        r = self.search.search("Lyon, Auvergne-Rhone-Alpes", limit=5)
        self.assertTrue(r["results"])
        self.assertEqual(r["results"][0]["name"], "Lyon")
        miss = self.search.search("Lyon, Zeeland", limit=5)
        self.assertEqual(miss["results"], [])

    def test_forward_no_match_warns(self):
        self._active()
        r = self.search.search("zzzzqqq", limit=5)
        self.assertEqual(r["results"], [])
        self.assertTrue(r["warnings"])

    def test_autocomplete_prefix(self):
        self._active()
        r = self.search.autocomplete("fra", limit=5)
        names = [s["name"] for s in r["suggestions"]]
        self.assertIn("France", names)
        # too-short queries refuse rather than spam
        r2 = self.search.autocomplete("f", limit=5)
        self.assertEqual(r2["suggestions"], [])

    def test_structured_geocode(self):
        self._active()
        r = self.search.geocode_structured(
            {"country": "FRA", "locality": "Lyon"}, limit=5)
        self.assertTrue(r["results"])
        self.assertEqual(r["results"][0]["name"], "Lyon")

    def test_structured_country_name_resolution(self):
        self._active()
        # country *name* resolves to its code — not a blind [:3] slice
        r = self.search.geocode_structured({"country": "France"},
                                           limit=5)
        self.assertTrue(r["results"])
        # unknown country warns and stays unconstrained rather than
        # silently filtering on a bogus code
        r2 = self.search.geocode_structured({"country": "Atlantis"},
                                            limit=5)
        self.assertTrue(any("did not resolve" in w
                            for w in r2["warnings"]))
        self.assertTrue(r2["results"])   # unconstrained -> still hits

    def test_reverse_geocode_containment(self):
        self._active()
        # inside the France polygon, near Lyon
        r = self.search.geocode_reverse(45.76, 4.83, limit=5)
        names = [x["name"] for x in r["results"]]
        self.assertIn("France", names)   # container
        self.assertIn("Lyon", names)     # nearest point
        fr = next(x for x in r["results"] if x["name"] == "France")
        self.assertTrue(fr.get("contained"))
        # coordinate outside all geometry still returns nearest + warning
        r2 = self.search.geocode_reverse(0.0, 0.0, limit=5)
        self.assertTrue(r2["warnings"])

    def test_reverse_rejects_bad_coords(self):
        self._active()
        with self.assertRaises(ValueError):
            self.search.geocode_reverse(91.0, 0.0)

    def test_no_active_index(self):
        # fresh DB state: no generation at all
        r = self.search.search("France")
        self.assertEqual(r["results"], [])
        self.assertIn("no active search index", r["warnings"][0])

    def test_licence_domains_propagate(self):
        self._active()
        r = self.search.search("France", limit=1)
        self.assertIn("open", r["results"][0]["licence_domains"])


@requires_pg
class SearchWorkflowTest(unittest.TestCase):
    """search_index pipeline end-to-end via real engine + workers."""

    def setUp(self):
        self.conn = fresh_conn()
        truncate_canonical(self.conn)
        from meridian.canonical.service import CanonicalService
        self.svc = CanonicalService(self.conn, actor="test")
        self.svc.trusted = True
        self.tmp = tempfile.TemporaryDirectory()
        _seed_rich_entity(self.conn, self.svc, name="Testville",
                          cls="city", point=(10.0, 50.0),
                          extra_asserts={"country_code": "TST",
                                         "population": 1000})
        self.rel = _build_release(self.conn, self.tmp.name)
        self.conn.commit()

    def tearDown(self):
        self.tmp.cleanup()
        self.conn.close()

    def test_search_index_workflow(self):
        import time as _t
        from meridian.pipeline import build_engine
        from meridian.workflow.worker import Worker
        e = build_engine(fresh_conn())
        sub = e.submit("search_index",
                       {"release_key": self.rel["release_key"]},
                       idempotency_key="si-1")
        e.conn.commit()
        wf = sub["workflow_id"]
        # single worker drains the 4 stages
        w = Worker(e, worker_id="sw1", lease_ttl=30.0)
        deadline = _t.monotonic() + 60
        while _t.monotonic() < deadline:
            if w.run_once() is None:
                st = self.conn.execute(
                    "SELECT status FROM workflows WHERE workflow_id=%s",
                    (wf,)).fetchone()[0]
                if st in ("completed", "failed"):
                    break
                _t.sleep(0.3)
        status = self.conn.execute(
            "SELECT status FROM workflows WHERE workflow_id=%s",
            (wf,)).fetchone()[0]
        self.assertEqual(status, "completed",
                         f"search_index status={status}")
        # generation is active and queryable
        from meridian.search.service import SearchService
        svc = SearchService(self.conn)
        active = svc.active_generation()
        self.assertIsNotNone(active)
        r = svc.search("Testville", limit=3)
        self.assertTrue(r["results"])
        self.assertEqual(r["results"][0]["name"], "Testville")


if __name__ == "__main__":
    unittest.main()
