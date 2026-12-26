#!/usr/bin/env python3
"""GEO-0005 D: entity-resolution engine tests (real PostGIS).

Golden scenarios: known positive/negative matches, blocking, idempotent
re-runs, signal evidence persisted. Never asserts auto-merge.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tests.db_util import requires_pg, fresh_conn, truncate_canonical  # noqa: E402


@requires_pg
class MatchEngineDbTest(unittest.TestCase):
    def setUp(self):
        self.conn = fresh_conn()
        truncate_canonical(self.conn)
        from meridian.canonical.service import CanonicalService
        self.svc = CanonicalService(self.conn, actor="test")
        self.svc.trusted = True
        self.svc.upsert_dataset("ds1", "prov1", {"title": "t"})
        self.run_id = self.svc.begin_extraction(
            "a" * 64, "ds1", "geojson", "1.0", "1.0")

    def tearDown(self):
        self.conn.close()

    def _entity(self, eclass="city", name=None, point=None, ext=None):
        import uuid
        from meridian.canonical import ids
        from meridian.canonical.geometry import GeometryInput
        eid = str(uuid.uuid4())
        self.conn.execute(
            "INSERT INTO entities (entity_id, entity_class, public_id,"
            " licence_domains) VALUES (%s,%s,%s,%s)",
            (eid, eclass, ids.public_id(eid), ["open"]))
        if name is not None:
            self.svc.record_assertion("entity", eid, "name", value=name,
                                      licence_domains=["open"])
        if point is not None:
            lon, lat = point
            self.svc.add_geometry_version(
                eid, GeometryInput(
                    payload={"type": "Point", "coordinates": [lon, lat]},
                    payload_format="geojson", source_crs="EPSG:4326",
                    axis_order="lon_lat"), licence_domains=["open"])
        if ext:
            for ns, xid in ext.items():
                self.svc.map_external_id(ns, xid, entity_id=eid,
                                         status="confirmed",
                                         licence_domains=["open"])
        return eid

    def _source(self, native, attrs, point=None, crs="EPSG:4326",
                axis="lon_lat"):
        from meridian.canonical.geometry import geojson_to_wkb
        srid, _ = self.svc.record_source_record(
            self.run_id, "ds1", "a" * 64, native, "geojson", "1.0", attrs,
            "open", geometry_wkb=(geojson_to_wkb(
                {"type": "Point", "coordinates": list(point)})
                if point else None),
            geometry_format="geojson" if point else None,
            source_crs=crs if point else None,
            axis_order=axis if point else None)
        return str(srid)

    def _candidates(self, srid):
        rows = self.conn.execute(
            "SELECT entity_id, score, signals, status FROM candidate_matches"
            " WHERE source_record_id=%s AND superseded_at IS NULL",
            (srid,)).fetchall()
        return rows

    def test_strong_match_via_multiple_signals(self):
        from meridian.match.engine import MatchEngine
        eid = self._entity(name="Springfield", point=(0.01, 0.01),
                           ext={"geonames": "12345"})
        self._entity(name="Shelbyville", point=(50.0, 50.0))
        srid = self._source("r1", {"name": "Springfield", "geonameid": "12345"},
                            point=(0.02, 0.02))
        MatchEngine(self.conn).match_run(
            self.run_id, {"ext_ids": {"geonames": "geonameid"},
                          "entity_class": "city"})
        cands = self._candidates(srid)
        self.assertEqual(len(cands), 1)
        eid_c, score, signals, status = cands[0]
        self.assertEqual(str(eid_c), eid)
        self.assertGreaterEqual(float(score), 0.8)
        self.assertIn(status, ("strong", "possible"))  # never auto-confirmed
        self.assertEqual(signals["signals"]["external_id"], 1.0)
        self.assertEqual(signals["signals"]["name"], 1.0)
        self.assertEqual(signals["decision"], "strong")

    def test_name_only_possible_match(self):
        from meridian.match.engine import MatchEngine
        eid = self._entity(name="Shelbyville", point=(50.0, 50.0))
        srid = self._source("r2", {"name": "Shelbyville"})  # no geometry
        MatchEngine(self.conn).match_run(
            self.run_id, {"entity_class": "city"})
        cands = self._candidates(srid)
        self.assertEqual(len(cands), 1)
        self.assertEqual(str(cands[0][0]), eid)
        self.assertIn(cands[0][3], ("strong", "possible"))

    def test_no_match_for_unrelated(self):
        from meridian.match.engine import MatchEngine
        self._entity(name="Shelbyville", point=(50.0, 50.0))
        srid = self._source("r3", {"name": "Zzyzx Quantum",
                                   "other": "nothing"},
                            point=(-120.0, 40.0))
        stats = MatchEngine(self.conn).match_run(
            self.run_id, {"entity_class": "city"})
        self.assertEqual(self._candidates(srid), [])
        self.assertGreaterEqual(stats["no_match"], 1)

    def test_spatial_candidates_respect_entity_class_before_distance(self):
        """Place matching must not geography-distance nearby other classes.

        GEO-0015: GeoNames NL points were compared against high-vertex
        PDOK municipality polygons because class filtering happened after
        spatial blocking. Candidates for a configured class are now
        selected in SQL; a nearby boundary/country remains visible only
        when no class is configured.
        """
        from meridian.canonical.geometry import geojson_to_wkb
        from meridian.match.engine import MatchEngine, DEFAULT_CONFIG
        boundary = self._entity(
            eclass="boundary", name="Amsterdam", point=(4.90, 52.37))
        place = self._entity(
            eclass="place", name="Amsterdam", point=(4.90, 52.37))
        eng = MatchEngine(self.conn, actor="t")
        wkb_hex = geojson_to_wkb(
            {"type": "Point", "coordinates": [4.90, 52.37]}).hex()
        cfg = dict(DEFAULT_CONFIG)
        cfg["entity_class"] = "place"
        classed = eng._spatial_candidates(wkb_hex, cfg)
        self.assertEqual(set(classed), {place})
        self.assertNotIn(boundary, classed)
        unfiltered = eng._spatial_candidates(wkb_hex, dict(DEFAULT_CONFIG))
        self.assertEqual(set(unfiltered), {place, boundary})
        srid = self._source(
            "r-place", {"name": "Amsterdam"}, point=(4.90, 52.37))
        MatchEngine(self.conn).match_run(
            self.run_id, {"entity_class": "place"})
        cands = self._candidates(srid)
        self.assertEqual({str(c[0]) for c in cands}, {place})

    def test_undeclared_crs_gets_no_geometry_signal(self):
        from meridian.match.engine import MatchEngine
        self._entity(name="Nowhere", point=(10.0, 10.0))
        srid = self._source("r4", {"name": "Nowhere"}, point=(10.0, 10.0),
                            crs=None)  # undeclared CRS -> source_crs NULL
        MatchEngine(self.conn).match_run(self.run_id, {})
        cands = self._candidates(srid)
        self.assertEqual(len(cands), 1)
        sig = cands[0][2]["signals"]
        self.assertIsNone(sig["geometry"])

    def test_idempotent_rerun_no_duplicates(self):
        from meridian.match.engine import MatchEngine
        self._entity(name="Springfield", point=(0.0, 0.0))
        self._source("r5", {"name": "Springfield"}, point=(0.001, 0.0))
        eng = MatchEngine(self.conn)
        eng.match_run(self.run_id, {"entity_class": "city"})
        n1 = self.conn.execute(
            "SELECT count(*) FROM candidate_matches").fetchone()[0]
        eng.match_run(self.run_id, {"entity_class": "city"})
        n2 = self.conn.execute(
            "SELECT count(*) FROM candidate_matches").fetchone()[0]
        self.assertEqual(n1, n2)
        self.assertGreaterEqual(n1, 1)

    def test_feature_class_gate(self):
        from meridian.match.engine import MatchEngine
        # entity is a 'waterbody', source maps to 'city' — name matches but class differs
        self._entity(eclass="waterbody", name="Mirror Lake")
        srid = self._source("r6", {"name": "Mirror Lake"})
        MatchEngine(self.conn).match_run(
            self.run_id, {"entity_class": "city", "possible": 0.3})
        # name sim 1.0*0.25 + class 0*0.10 -> score ~0.71 with geom None
        # possible=0.3 -> candidate exists but decision reflects low class
        cands = self._candidates(srid)
        self.assertTrue(all(c[2]["signals"]["feature_class"] == 0.0
                            for c in cands))


if __name__ == "__main__":
    unittest.main()


@requires_pg
class NameBlockingIndexTest(MatchEngineDbTest):
    """GEO-0011: name blocking must stay correct AND index-supported.
    Inherits the helpers; its own tests only."""

    def test_blocking_semantics_unchanged_for_punctuation(self):
        """New bounded-prefix query == the original unbounded query."""
        from meridian.match.engine import MatchEngine, DEFAULT_CONFIG
        from meridian.match.engine import normalize_name
        names = ["St. Paul's Cathedral", "Stockholm", "Zurich", "St Pauls",
                 "Saint-Étienne", "  Zürich  Airport", "ZÜRICH", "x"]
        for n in names:
            self._entity(name=n)
        eng = MatchEngine(self.conn, actor="t")
        cfg = dict(DEFAULT_CONFIG)

        def reference(src_name):
            prefix = normalize_name(src_name)[: int(cfg["name_block_prefix"])]
            return {str(r[0]) for r in self.conn.execute(
                "SELECT DISTINCT a.subject_id FROM assertions a WHERE"
                " a.subject_type='entity' AND a.predicate='name' AND"
                " a.status='current' AND btrim(regexp_replace("
                "regexp_replace(lower(btrim(a.value #>> '{}')),"
                " '[^\\w\\s]', ' ', 'g'), '\\s+', ' ', 'g')) LIKE %s",
                (prefix + "%",)).fetchall()}
        for probe in ["St Pauls cathedral", "Stockholm", "zurich", "Saint",
                      "x", "Zürich"]:
            got = eng._name_candidates(
                {"attributes": {cfg["name_field"]: probe}}, cfg)
            self.assertEqual(set(got), reference(probe), probe)
        # and the punctuation case really does block on 'st p'
        got = eng._name_candidates(
            {"attributes": {cfg["name_field"]: "St Pauls cathedral"}}, cfg)
        self.assertEqual(len(got), 2)       # St. Paul's Cathedral, St Pauls

    def test_long_names_do_not_break_blocking(self):
        from meridian.match.engine import MatchEngine, DEFAULT_CONFIG
        long = "Alpha " + ("very long name segment " * 200)
        eid = self._entity(name=long)               # >> btree row limit
        eng = MatchEngine(self.conn, actor="t")
        cfg = dict(DEFAULT_CONFIG)
        got = eng._name_candidates(
            {"attributes": {cfg["name_field"]: "Alpha centauri"}}, cfg)
        self.assertEqual(got, [eid])

    def test_block_index_exists_and_is_usable(self):
        self._entity(name="Zurich")
        self.conn.execute("SET LOCAL enable_seqscan = off")
        plan = "\n".join(r[0] for r in self.conn.execute(
            "EXPLAIN SELECT a.subject_id FROM assertions a WHERE"
            " a.subject_type='entity' AND a.predicate='name' AND"
            " a.status='current' AND left(btrim(regexp_replace("
            "regexp_replace(lower(btrim(a.value #>> '{}')), '[^\\w\\s]',"
            " ' ', 'g'), '\\s+', ' ', 'g')), 32) LIKE 'zur%'",
            prepare=False).fetchall())
        self.assertIn("assertions_entity_name_block_idx", plan)
