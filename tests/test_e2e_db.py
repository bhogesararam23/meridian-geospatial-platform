"""E2E pipeline + extraction staging + concurrency tests (DB-backed)."""
import hashlib
import json
import unittest
from concurrent.futures import ThreadPoolExecutor

from tests.db_util import requires_pg, fresh_conn, truncate_canonical
from meridian.canonical.service import CanonicalService
from meridian.canonical.proposals import ProposalService
from meridian.canonical.geometry import GeometryInput
from meridian.extract.runner import run_extraction
from meridian import db as meridian_db

GEOJSON = json.dumps({"type": "FeatureCollection", "features": [
    {"type": "Feature", "id": "fn1",
     "properties": {"name": "Berlin", "population": 3645000},
     "geometry": {"type": "Point", "coordinates": [13.405, 52.52]}},
    {"type": "Feature", "id": "fn2",
     "properties": {"name": "Munich", "population": 1488000},
     "geometry": {"type": "Point", "coordinates": [11.58, 48.14]}},
]}).encode()

CSV = b"id,lon,lat,name\nc1,13.4,52.5,BerlinCsv\nc2,11.5,48.1,MunichCsv\n"


def _decide_accept(ps, proposal_id):
    ps.record_verdict(proposal_id, "independent-validator", "2.0", "pass")
    return ps.decide(proposal_id)


@requires_pg
class TestExtractionStaging(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.conn = fresh_conn()

    @classmethod
    def tearDownClass(cls):
        cls.conn.rollback()
        cls.conn.close()

    def setUp(self):
        truncate_canonical(self.conn)
        self.svc = CanonicalService(self.conn, actor="test")
        self.ps = ProposalService(self.conn, actor="test")
        self.svc.upsert_source("synthetic", {"provider_id": "synthetic"})
        self.svc.upsert_dataset("synth-ds", "synthetic", {"dataset_id": "synth-ds"})
        self.svc.upsert_release("synth-ds@1.0", "synth-ds", "1.0", ["open"], {})

    def tearDown(self):
        self.conn.rollback()

    def test_geojson_extraction_produces_source_records(self):
        r = run_extraction(self.conn, GEOJSON, dataset_id="synth-ds",
                           licence_domain="open", release_id="synth-ds@1.0",
                           actor="test")
        self.assertEqual(r["records_accepted"], 2)
        rows = self.conn.execute(
            "SELECT source_native_id, attributes->>'name', licence_domain"
            " FROM source_records ORDER BY source_native_id").fetchall()
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0][1], "Berlin")
        # snapshot checksum recorded
        self.assertEqual(r["snapshot_sha256"], hashlib.sha256(GEOJSON).hexdigest())

    def test_reextraction_idempotent(self):
        r1 = run_extraction(self.conn, GEOJSON, dataset_id="synth-ds",
                            licence_domain="open", actor="test")
        r2 = run_extraction(self.conn, GEOJSON, dataset_id="synth-ds",
                            licence_domain="open", actor="test")
        self.assertEqual(r1["records_accepted"], 2)
        self.assertEqual(r2["records_accepted"], 0)  # dedup hit
        n = self.conn.execute("SELECT count(*) FROM source_records").fetchone()[0]
        self.assertEqual(n, 2)

    def test_changed_adapter_version_distinguishable(self):
        r1 = run_extraction(self.conn, GEOJSON, dataset_id="synth-ds",
                            licence_domain="open", actor="test")
        # bump adapter version -> distinguishable run, no dedup vs v1.0 rows
        from meridian.extract import adapters
        old = adapters.ADAPTERS["geojson"]["version"]
        adapters.ADAPTERS["geojson"]["version"] = "9.9"
        try:
            r2 = run_extraction(self.conn, GEOJSON, dataset_id="synth-ds",
                                licence_domain="open", actor="test")
        finally:
            adapters.ADAPTERS["geojson"]["version"] = old
        self.assertNotEqual(r1["run_id"], r2["run_id"])
        n = self.conn.execute("SELECT count(*) FROM source_records").fetchone()[0]
        self.assertEqual(n, 4)

    def test_csv_extraction(self):
        r = run_extraction(self.conn, CSV, dataset_id="synth-ds",
                           adapter="csv", licence_domain="open",
                           lon_column="lon", lat_column="lat", id_column="id",
                           actor="test")
        self.assertEqual(r["records_accepted"], 2)

    def test_extraction_failure_recorded(self):
        with self.assertRaises(json.JSONDecodeError):
            run_extraction(self.conn, b"not json{{{", dataset_id="synth-ds",
                           licence_domain="open", actor="test")
        row = self.conn.execute(
            "SELECT status, error FROM extraction_runs ORDER BY started_at DESC"
            " LIMIT 1").fetchone()
        self.assertEqual(row[0], "failed")
        self.assertIsNotNone(row[1])

    def test_extractor_cannot_write_canonical(self):
        run_extraction(self.conn, GEOJSON, dataset_id="synth-ds",
                       licence_domain="open", actor="test")
        n = self.conn.execute("SELECT count(*) FROM entities").fetchone()[0]
        self.assertEqual(n, 0)  # extraction never creates entities


@requires_pg
class TestEndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.conn = fresh_conn()

    @classmethod
    def tearDownClass(cls):
        cls.conn.rollback()
        cls.conn.close()

    def setUp(self):
        truncate_canonical(self.conn)
        self.svc = CanonicalService(self.conn, actor="e2e")
        self.ps = ProposalService(self.conn, actor="e2e")
        self.svc.upsert_source("synthetic", {"provider_id": "synthetic"})
        self.svc.upsert_dataset("synth-ds", "synthetic", {"dataset_id": "synth-ds"})
        self.svc.upsert_release("synth-ds@1.0", "synth-ds", "1.0", ["open"], {})

    def tearDown(self):
        self.conn.rollback()

    def test_full_pipeline(self):
        # 1. extract
        ext = run_extraction(self.conn, GEOJSON, dataset_id="synth-ds",
                             licence_domain="open", release_id="synth-ds@1.0",
                             actor="e2e")
        self.assertEqual(ext["records_accepted"], 2)
        srs = self.conn.execute(
            "SELECT source_record_id, source_native_id FROM source_records"
            " ORDER BY source_native_id").fetchall()

        # 2. candidate match + assertions from source records
        for srid, native in srs:
            name = "Berlin" if native == "fn1" else "Munich"
            self.svc.record_assertion(
                "source_record", srid, "name", value=name,
                origin_type="source_record", origin_id=srid,
                licence_domains=["open"])

        # 3. propose entity for Berlin with provenance
        berlin_sr = srs[0][0]
        r = self.ps.submit(
            "entity_create",
            {"entity_class": "city",
             "attributes": {"name": "Berlin", "population": 3645000},
             "source_record_id": berlin_sr},
            ["open"], agent_id="extractor/1.0", idempotency_key="e2e-berlin-01")
        # 4. verdict + policy
        self.ps.record_verdict(r["proposal_id"], "validator/2.0", "1.0", "pass")
        d = self.ps.decide(r["proposal_id"])
        self.assertEqual(d["decision"], "accept")

        # 5. entity exists, public id correct, assertions present
        eid = self.conn.execute(
            "SELECT affected_ids->>0 FROM change_events WHERE proposal_id=%s"
            " AND event_type='entity_created'", (r["proposal_id"],)).fetchone()[0]
        ent = self.svc.get_entity(eid)
        self.assertEqual(ent["public_id"], f"mer:entity/{eid}")
        self.assertEqual(ent["lifecycle_status"], "active")
        self.assertTrue(self.svc.assertions_for("entity", eid))

        # 6. geometry version via proposal
        g = self.ps.submit(
            "geometry_add",
            {"entity_id": eid,
             "geometry": {"payload": {"type": "Point", "coordinates": [13.405, 52.52]},
                          "payload_format": "geojson", "source_crs": "OGC:CRS84",
                          "axis_order": "lon_lat"}},
            ["open"], agent_id="extractor/1.0", idempotency_key="e2e-geom-001")
        _decide_accept(self.ps, g["proposal_id"])
        gv = self.svc.geometry_versions_for(eid)
        self.assertEqual(len(gv), 1)
        self.assertEqual(gv[0]["validity"], "valid")
        self.assertEqual(gv[0]["geom_geojson"]["coordinates"], [13.405, 52.52])

        # 7. provenance chain: source_record -> assertion -> entity -> geometry
        self.svc.provenance_for("entity", eid, direction="in", depth=2)
        # entity assertions exist; change events recorded
        hist = self.svc.change_history(eid)
        self.assertTrue(any(h["event_type"] == "geometry_added" for h in hist))

        # 8. re-run extraction -> no duplicates; re-decide -> no re-apply
        ext2 = run_extraction(self.conn, GEOJSON, dataset_id="synth-ds",
                              licence_domain="open", actor="e2e")
        self.assertEqual(ext2["records_accepted"], 0)
        d2 = self.ps.decide(r["proposal_id"])
        self.assertTrue(d2.get("idempotent_replay"))
        n_ent = self.conn.execute("SELECT count(*) FROM entities").fetchone()[0]
        self.assertEqual(n_ent, 1)

    def test_negative_invalid_geometry_quarantined(self):
        eid_r = self.ps.submit("entity_create",
                               {"entity_class": "place",
                                "attributes": {"name": "neg"}},
                               ["open"], agent_id="a", idempotency_key="neg-geom-01")
        _decide_accept(self.ps, eid_r["proposal_id"])
        eid = self.conn.execute(
            "SELECT affected_ids->>0 FROM change_events WHERE proposal_id=%s"
            " AND event_type='entity_created'", (eid_r["proposal_id"],)).fetchone()[0]
        # policy/1.1 runs real normalization: invalid geometry is a hard
        # reject at decision time — it never reaches canonical storage
        g = self.ps.submit(
            "geometry_add",
            {"entity_id": eid,
             "geometry": {"payload": {"type": "Polygon",
                                      "coordinates": [[[0,0],[2,2],[2,0],[0,2],[0,0]]]},
                          "payload_format": "geojson", "source_crs": "OGC:CRS84",
                          "axis_order": "lon_lat"}},
            ["open"], agent_id="a", idempotency_key="neg-geom-02")
        self.ps.record_verdict(g["proposal_id"], "independent-validator", "2.0", "pass")
        d = self.ps.decide(g["proposal_id"])
        self.assertEqual(d["decision"], "reject")
        gv = self.svc.geometry_versions_for(eid)
        self.assertEqual(gv, [])
        # the evidence-plane path still preserves invalid input verbatim,
        # marked quarantined — original bytes are never silently dropped
        res = self.svc.add_geometry_version(
            eid, GeometryInput(
                payload={"type": "Polygon",
                         "coordinates": [[[0,0],[2,2],[2,0],[0,2],[0,0]]]},
                payload_format="geojson", source_crs="OGC:CRS84",
                axis_order="lon_lat"),
            licence_domains=["open"])
        self.assertEqual(res["validity"], "invalid_quarantined")

    def test_negative_osm_domain_isolation(self):
        # entity created under osm domain keeps it; cannot be laundered
        r = self.ps.submit("entity_create",
                           {"entity_class": "road", "attributes": {"name": "o"}},
                           ["osm"], agent_id="a", idempotency_key="osm-iso-001")
        _decide_accept(self.ps, r["proposal_id"])
        eid = self.conn.execute(
            "SELECT affected_ids->>0 FROM change_events WHERE proposal_id=%s"
            " AND event_type='entity_created'", (r["proposal_id"],)).fetchone()[0]
        ent = self.svc.get_entity(eid)
        self.assertIn("osm", ent["licence_domains"])
        # merge with open-domain entity unions domains — osm retained
        r2 = self.ps.submit("entity_create",
                            {"entity_class": "road", "attributes": {"name": "p"}},
                            ["open"], agent_id="a", idempotency_key="osm-iso-002")
        _decide_accept(self.ps, r2["proposal_id"])
        eid2 = self.conn.execute(
            "SELECT affected_ids->>0 FROM change_events WHERE proposal_id=%s"
            " AND event_type='entity_created'", (r2["proposal_id"],)).fetchone()[0]
        m = self.ps.submit("merge_accept",
                           {"entity_ids": [eid, eid2], "survivor_id": eid,
                            "reason": "test"},
                           ["open", "osm"], agent_id="a", idempotency_key="osm-m-001")
        _decide_accept(self.ps, m["proposal_id"])
        ent = self.svc.get_entity(eid)
        self.assertIn("osm", ent["licence_domains"])


@requires_pg
class TestConcurrency(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.conn = fresh_conn()

    @classmethod
    def tearDownClass(cls):
        cls.conn.rollback()
        cls.conn.close()

    def setUp(self):
        truncate_canonical(self.conn)
        self.svc = CanonicalService(self.conn, actor="test")

    def tearDown(self):
        self.conn.rollback()

    def test_duplicate_proposal_submission_concurrent(self):
        def submit(_):
            c = fresh_conn()
            try:
                p = ProposalService(c)
                res = p.submit("entity_create",
                               {"entity_class": "city",
                                "attributes": {"name": "c"}},
                               ["open"], agent_id="a",
                               idempotency_key="conc-idem-001")
                c.commit()
                return res["proposal_id"]
            finally:
                c.close()
        with ThreadPoolExecutor(max_workers=4) as ex:
            ids_ = list(ex.map(submit, range(8)))
        self.assertEqual(len(set(ids_)), 1)
        n = self.conn.execute("SELECT count(*) FROM proposals").fetchone()[0]
        self.assertEqual(n, 1)

    def test_concurrent_entity_creates_unique_ids(self):
        def make(i):
            c = fresh_conn()
            try:
                p = ProposalService(c)
                r = p.submit("entity_create",
                             {"entity_class": "poi", "attributes": {"name": "p"}},
                             ["open"], agent_id="a",
                             idempotency_key=f"conc-ent-{i:04d}")
                p.record_verdict(r["proposal_id"], "v", "1", "pass")
                d = p.decide(r["proposal_id"])
                return d["decision"]
            finally:
                c.close()
        with ThreadPoolExecutor(max_workers=6) as ex:
            results = list(ex.map(make, range(12)))
        self.assertTrue(all(d == "accept" for d in results))
        n = self.conn.execute("SELECT count(*) FROM entities").fetchone()[0]
        self.assertEqual(n, 12)

    def test_concurrent_conflicting_assertions_both_preserved(self):
        eid = self.conn.execute(
            "INSERT INTO entities (entity_id, entity_class, public_id)"
            " VALUES (gen_random_uuid(),'city','mer:entity/x') RETURNING entity_id"
        ).fetchone()[0]
        self.conn.commit()
        eid = str(eid)
        def write(i):
            c = fresh_conn()
            try:
                s = CanonicalService(c)
                aid = s.record_assertion("entity", eid, "disputed_attr",
                                         value=f"v{i}", licence_domains=["open"])
                c.commit()
                return aid
            finally:
                c.close()
        with ThreadPoolExecutor(max_workers=4) as ex:
            list(ex.map(write, range(8)))
        n = self.conn.execute(
            "SELECT count(*) FROM assertions WHERE subject_id=%s", (eid,)).fetchone()[0]
        self.assertEqual(n, 8)  # conflicting claims coexist

    def test_failed_transaction_leaves_no_partial_state(self):
        c = fresh_conn()
        try:
            s = CanonicalService(c)
            s.record_observation("a", "m", "1")
            c.rollback()  # simulate crash mid-work
            n = c.execute("SELECT count(*) FROM observations").fetchone()[0]
            self.assertEqual(n, 0)
        finally:
            c.close()

    def test_migration_idempotent(self):
        c = fresh_conn()
        try:
            first = meridian_db.migrate(c)
            second = meridian_db.migrate(c)
            self.assertEqual(first, [])
            self.assertEqual(second, [])
        finally:
            c.close()


if __name__ == "__main__":
    unittest.main()
