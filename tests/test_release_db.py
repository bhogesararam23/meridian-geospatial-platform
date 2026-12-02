#!/usr/bin/env python3
"""GEO-0005 G: release build / gates / activation / rollback / reproducibility."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tests.db_util import requires_pg, fresh_conn, truncate_canonical  # noqa: E402


def _seed_entity(conn, svc, name="Testville", point=(10.0, 50.0)):
    import uuid
    from meridian.canonical import ids
    from meridian.canonical.geometry import GeometryInput, geojson_to_wkb
    eid = str(uuid.uuid4())
    conn.execute(
        "INSERT INTO entities (entity_id, entity_class, public_id,"
        " licence_domains) VALUES (%s,'city',%s,'{open}')",
        (eid, ids.public_id(eid)))
    svc.record_assertion("entity", eid, "name", value=name,
                         licence_domains=["open"])
    # provenance so release gate passes
    srid = "11111111-1111-1111-1111-111111111111"
    conn.execute(
        "INSERT INTO provenance_links (from_type, from_id, to_type, to_id,"
        " relation) VALUES ('proposal', gen_random_uuid(), 'entity', %s,"
        " 'accepted_via') ON CONFLICT DO NOTHING", (eid,))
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
        with self.assertRaises(Exception) as cm:
            self._rs().build({}, self.out)
        self.assertIn("unclassified", str(cm.exception))

    def test_gates_reject_missing_provenance(self):
        import uuid
        from meridian.canonical import ids
        eid = str(uuid.uuid4())
        self.conn.execute(
            "INSERT INTO entities (entity_id, entity_class, public_id,"
            " licence_domains) VALUES (%s,'city',%s,'{open}')",
            (eid, ids.public_id(eid)))
        with self.assertRaises(Exception) as cm:
            self._rs().build({}, self.out)
        self.assertIn("provenance", str(cm.exception))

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
        with self.assertRaises(Exception):
            self._rs().build({}, self.out)


if __name__ == "__main__":
    unittest.main()
