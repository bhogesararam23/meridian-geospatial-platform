#!/usr/bin/env python3
"""GEO-0005 G: release build / gates / activation / rollback / reproducibility."""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tests.db_util import requires_pg, fresh_conn, truncate_canonical  # noqa: E402


def _seed_source_record(conn):
    """Minimal real lineage: source → dataset → extraction_run →
    source_record, for release-gate provenance checks."""
    import uuid
    conn.execute(
        "INSERT INTO sources (source_id, record) VALUES ('testsrc','{}')"
        " ON CONFLICT DO NOTHING")
    conn.execute(
        "INSERT INTO datasets (dataset_id, provider_id, record)"
        " VALUES ('testds','testsrc','{}') ON CONFLICT DO NOTHING")
    run_id = conn.execute(
        "INSERT INTO extraction_runs (snapshot_sha256, dataset_id, adapter,"
        " adapter_version, schema_map_version, status)"
        " VALUES ('snaptest','testds','geojson','1.0','1.0','completed')"
        " RETURNING run_id").fetchone()[0]
    srid = conn.execute(
        "INSERT INTO source_records (run_id, dataset_id, snapshot_sha256,"
        " source_native_id, licence_domain, adapter, adapter_version)"
        " VALUES (%s,'testds','snaptest',%s,'open','geojson','1.0')"
        " RETURNING source_record_id",
        (run_id, f"native-{uuid.uuid4()}")).fetchone()[0]
    return str(srid)


def _seed_entity(conn, svc, name="Testville", point=(10.0, 50.0)):
    import uuid
    from meridian.canonical import ids
    from meridian.canonical.geometry import GeometryInput
    eid = str(uuid.uuid4())
    conn.execute(
        "INSERT INTO entities (entity_id, entity_class, public_id,"
        " licence_domains) VALUES (%s,'city',%s,'{open}')",
        (eid, ids.public_id(eid)))
    svc.record_assertion("entity", eid, "name", value=name,
                         licence_domains=["open"])
    # provenance so release gate passes: real source_record lineage
    srid = _seed_source_record(conn)
    conn.execute(
        "INSERT INTO provenance_links (from_type, from_id, to_type, to_id,"
        " relation) VALUES ('source_record', %s, 'entity', %s,"
        " 'derived_from') ON CONFLICT DO NOTHING", (srid, eid))
    if point:
        svc.add_geometry_version(
            eid, GeometryInput(
                payload={"type": "Point", "coordinates": list(point)},
                payload_format="geojson", source_crs="EPSG:4326",
                axis_order="lon_lat"), licence_domains=["open"])
    return eid


@requires_pg
class ReleaseTest(unittest.TestCase):
    def setUp(self):
        self.conn = fresh_conn()
        truncate_canonical(self.conn)
        from meridian.canonical.service import CanonicalService
        self.svc = CanonicalService(self.conn, actor="test")
        self.svc.trusted = True
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name) / "releases"

    def tearDown(self):
        self.tmp.cleanup()
        self.conn.close()

    def _rs(self):
        from meridian.release.engine import ReleaseService
        return ReleaseService(self.conn, actor="test/release")

    def test_build_manifest_and_artifacts(self):
        _seed_entity(self.conn, self.svc)
        res = self._rs().build({}, self.out, formats=["geojson", "geoparquet"])
        self.assertTrue(res["release_key"].startswith("rel-"))
        kinds = {a["kind"] for a in res["artifacts"]}
        self.assertIn("geojson", kinds)
        self.assertIn("geoparquet", kinds)
        # manifest persisted + artifact rows
        m = self.conn.execute(
            "SELECT manifest, manifest_sha256 FROM releases"
            " WHERE release_id=%s", (res["release_id"],)).fetchone()
        self.assertEqual(m[1], res["manifest_sha256"])
        self.assertEqual(m[0]["feature_count"], 1)
        self.assertIn("versions", m[0])
        self.assertIn("licence", m[0])

    def test_gates_reject_unclassified(self):
        import uuid
        from meridian.canonical import ids
        eid = str(uuid.uuid4())
        self.conn.execute(
            "INSERT INTO entities (entity_id, entity_class, public_id,"
            " licence_domains) VALUES (%s,'city',%s,'{unclassified}')",
            (eid, ids.public_id(eid)))
        from meridian.release.engine import ReleaseError
        with self.assertRaises(ReleaseError) as cm:
            self._rs().build({}, self.out)
        self.assertIn("unclassified", str(cm.exception))

    def test_gates_reject_missing_provenance(self):
        import uuid
        from meridian.canonical import ids
        from meridian.release.engine import ReleaseError
        eid = str(uuid.uuid4())
        self.conn.execute(
            "INSERT INTO entities (entity_id, entity_class, public_id,"
            " licence_domains) VALUES (%s,'city',%s,'{open}')",
            (eid, ids.public_id(eid)))
        with self.assertRaises(ReleaseError) as cm:
            self._rs().build({}, self.out)
        self.assertIn("lineage", str(cm.exception))

    def test_activation_and_rollback(self):
        _seed_entity(self.conn, self.svc, name="A", point=(1, 1))
        rs = self._rs()
        r1 = rs.build({}, self.out / "r1", formats=["geojson"])
        rs.activate(r1["release_id"])
        st = self.conn.execute(
            "SELECT status FROM releases WHERE release_id=%s",
            (r1["release_id"],)).fetchone()[0]
        self.assertEqual(st, "active")
        # second release + rollback to first
        _seed_entity(self.conn, self.svc, name="B", point=(2, 2))
        r2 = rs.build({}, self.out / "r2", formats=["geojson"])
        rs.activate(r2["release_id"])
        rb = rs.rollback(r1["release_id"], reason="test rollback")
        self.assertEqual(rb["status"], "active")
        acts = self.conn.execute(
            "SELECT action, count(*) FROM release_activations"
            " GROUP BY action").fetchall()
        self.assertIn(("activate", 2), acts)
        self.assertIn(("rollback", 1), acts)
        # only one active at a time
        n_active = self.conn.execute(
            "SELECT count(*) FROM releases WHERE status='active'"
        ).fetchone()[0]
        self.assertEqual(n_active, 1)

    def test_geojson_export_batches_geometry_reads(self):
        _seed_entity(self.conn, self.svc, name="A", point=(1, 1))
        _seed_entity(self.conn, self.svc, name="B", point=(2, 2))
        _seed_entity(self.conn, self.svc, name="C", point=(3, 3))
        counted = {"n": 0}
        real = self.conn.execute

        def wrapped(sql, params=None):
            text = sql if isinstance(sql, str) else str(sql)
            if "ST_AsGeoJSON" in text:
                counted["n"] += 1
            if params is None:
                return real(sql)
            return real(sql, params)

        self.conn.execute = wrapped  # type: ignore[method-assign]
        try:
            res = self._rs().build({}, self.out / "batch", formats=["geojson"])
        finally:
            self.conn.execute = real  # type: ignore[method-assign]
        self.assertEqual(res["feature_count"], 3)
        self.assertEqual(counted["n"], 1)
        art = [a for a in res["artifacts"] if a["kind"] == "geojson"][0]
        from meridian.storage import read_ref
        payload = read_ref(art["locator"])
        self.assertEqual(payload.count(b'"type":"Point"'), 3)

    def test_reproducible_artifact_checksums(self):
        _seed_entity(self.conn, self.svc)
        rs = self._rs()
        r1 = rs.build({}, self.out / "a", formats=["geojson"])
        r2 = rs.build({}, self.out / "b", formats=["geojson"])
        # artifact bytes identical across builds (deterministic ordering)
        a1 = [x for x in r1["artifacts"] if x["kind"] == "geojson"][0]
        a2 = [x for x in r2["artifacts"] if x["kind"] == "geojson"][0]
        self.assertEqual(a1["sha256"], a2["sha256"])
        # manifest sha differs only by volatile build metadata
        self.assertNotEqual(r1["manifest_sha256"], r2["manifest_sha256"])

    def test_empty_scope_rejected(self):
        from meridian.release.engine import ReleaseError
        with self.assertRaises(ReleaseError):
            self._rs().build({}, self.out)

    def test_rollback_rejects_never_activated(self):
        """Review 3: rollback may only reactivate a previously-active
        ('retired') release — never a 'built' one that skipped gates."""
        from meridian.release.engine import ReleaseError
        _seed_entity(self.conn, self.svc)
        rs = self._rs()
        r1 = rs.build({}, self.out / "r1", formats=["geojson"])
        rs.activate(r1["release_id"])
        _seed_entity(self.conn, self.svc, name="B", point=(2, 2))
        r2 = rs.build({}, self.out / "r2", formats=["geojson"])
        rs.activate(r2["release_id"])
        # r1 is retired -> rollback OK; a fresh 'built' release is not
        _seed_entity(self.conn, self.svc, name="C", point=(3, 3))
        r3 = rs.build({}, self.out / "r3", formats=["geojson"])
        with self.assertRaises(ReleaseError):
            rs.rollback(r3["release_id"])

    def test_activate_detects_tampered_artifact(self):
        """Review 3: activation re-hashes stored artifacts — a modified
        file must fail, not activate silently."""
        from meridian.release.engine import ReleaseError
        _seed_entity(self.conn, self.svc)
        rs = self._rs()
        r1 = rs.build({}, self.out / "r1", formats=["geojson"])
        art = [a for a in r1["artifacts"] if a["kind"] == "geojson"][0]
        loc = art["locator"]
        from meridian.storage import _local_path
        _local_path(loc).write_bytes(b'{"tampered": true}')
        with self.assertRaises(ReleaseError):
            rs.activate(r1["release_id"])


if __name__ == "__main__":
    unittest.main()
