#!/usr/bin/env python3
"""GEO-0006 G: tile server HTTP tests — TileJSON, PMTiles byte-range
serving, ETag/304, dynamic release-pinned MVT endpoint guards.
DB-gated (needs PostGIS); archive bytes are opaque to the server."""
import hashlib
import sys
import tempfile
import unittest
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from db_util import requires_pg, truncate_canonical, fresh_conn  # noqa: E402


@requires_pg
class TileServerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from fastapi.testclient import TestClient
        from meridian.tile.server import app
        cls.client = TestClient(app)

    def setUp(self):
        self.conn = fresh_conn()
        truncate_canonical(self.conn)
        self.tmp = tempfile.TemporaryDirectory()
        # opaque archive payload — server serves bytes, never parses
        self.payload = bytes((i * 31 + 7) % 256 for i in range(20000))
        p = Path(self.tmp.name) / "tiles.pmtiles"
        p.write_bytes(self.payload)
        self.sha = hashlib.sha256(self.payload).hexdigest()
        self.locator = "file:///" + str(p).replace("\\", "/")
        # minimal release row + tileset row
        self.release_id = str(uuid.uuid4())
        gvid = str(uuid.uuid4())
        import json
        manifest = {"canonical_state": {"e1": {"geometry_versions": [
            {"geometry_version_id": gvid, "validity": "valid",
             "valid_from": None, "valid_to": None}]}}}
        self.conn.execute(
            "INSERT INTO releases (release_id, release_key, version,"
            " status, manifest, manifest_sha256, licence_domains)"
            " VALUES (%s,%s,1,'built',%s,%s,'{}')",
            (self.release_id, "rel-test-tile", json.dumps(manifest),
             "0" * 64))
        self.conn.execute(
            "INSERT INTO tile_tilesets (tileset_id, tileset_key,"
            " release_id, matrix_id, min_zoom, max_zoom, status,"
            " pmtiles_locator, pmtiles_sha256, tile_count, manifest,"
            " created_by) VALUES (gen_random_uuid(),%s,%s,'webmerc',"
            " 0,5,'built',%s,%s,10,'{}','test')",
            ("ts-test-webmerc", self.release_id, self.locator, self.sha))
        self.conn.commit()

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def test_health(self):
        r = self.client.get("/health")
        self.assertEqual(r.status_code, 200)

    def test_list_and_tilejson(self):
        r = self.client.get("/tiles")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["tilesets"][0]["tileset_key"],
                         "ts-test-webmerc")
        r = self.client.get("/tiles/ts-test-webmerc/tilejson.json")
        self.assertEqual(r.status_code, 200)
        j = r.json()
        self.assertEqual(j["matrix"], "webmerc")
        self.assertEqual(j["release_id"], self.release_id)
        self.assertEqual(j["minzoom"], 0)
        self.assertEqual(j["maxzoom"], 5)
        # unreadable archive and no recorded extent: matrix bounds, no guess
        self.assertEqual(j["bounds"][0], -180.0)
        self.assertNotIn("center", j)
        self.assertNotIn("data_extent", j["tilejson_metadata"])

    def test_missing_tileset_404(self):
        self.assertEqual(self.client.get(
            "/tiles/nope/tilejson.json").status_code, 404)
        self.assertEqual(self.client.get(
            "/tiles/nope/archive.pmtiles").status_code, 404)

    def test_full_archive_get(self):
        r = self.client.get("/tiles/ts-test-webmerc/archive.pmtiles")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.content, self.payload)
        self.assertIn("immutable", r.headers["cache-control"])
        self.assertTrue(r.headers["etag"].startswith('"'))

    def test_range_request_206(self):
        r = self.client.get("/tiles/ts-test-webmerc/archive.pmtiles",
                            headers={"Range": "bytes=100-199"})
        self.assertEqual(r.status_code, 206)
        self.assertEqual(r.content, self.payload[100:200])
        self.assertEqual(r.headers["content-range"],
                         f"bytes 100-199/{len(self.payload)}")

    def test_range_open_end_and_suffix(self):
        r = self.client.get("/tiles/ts-test-webmerc/archive.pmtiles",
                            headers={"Range": "bytes=19900-"})
        self.assertEqual(r.status_code, 206)
        self.assertEqual(len(r.content), 100)
        r = self.client.get("/tiles/ts-test-webmerc/archive.pmtiles",
                            headers={"Range": "bytes=-50"})
        self.assertEqual(r.status_code, 206)
        self.assertEqual(r.content, self.payload[-50:])

    def test_range_invalid_416(self):
        r = self.client.get("/tiles/ts-test-webmerc/archive.pmtiles",
                            headers={"Range": "bytes=999999-"})
        self.assertEqual(r.status_code, 416)
        r = self.client.get("/tiles/ts-test-webmerc/archive.pmtiles",
                            headers={"Range": "bytes=50-10"})
        self.assertEqual(r.status_code, 416)
        # zero-length suffix is not a valid range
        r = self.client.get("/tiles/ts-test-webmerc/archive.pmtiles",
                            headers={"Range": "bytes=-0"})
        self.assertEqual(r.status_code, 416)

    def test_etag_304(self):
        r1 = self.client.get("/tiles/ts-test-webmerc/archive.pmtiles")
        etag = r1.headers["etag"]
        r2 = self.client.get("/tiles/ts-test-webmerc/archive.pmtiles",
                             headers={"If-None-Match": etag})
        self.assertEqual(r2.status_code, 304)

    def test_dynamic_tile_guards(self):
        # unknown release -> 404
        r = self.client.get("/dynamic/nope/places/1/0/0.mvt")
        self.assertEqual(r.status_code, 404)
        # pinned release with manifest gvid but no matching geometry
        # rows -> empty 200 MVT (never errors, never leaks staging)
        r = self.client.get("/dynamic/rel-test-tile/places/1/0/0.mvt")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.content, b"")
        self.assertEqual(r.headers["x-release"], "rel-test-tile")

    def test_dynamic_failed_release_409(self):
        self.conn.execute(
            "UPDATE releases SET status='failed' WHERE release_key=%s",
            ("rel-test-tile",))
        self.conn.commit()
        r = self.client.get("/dynamic/rel-test-tile/places/1/0/0.mvt")
        self.assertEqual(r.status_code, 409)

    def test_dynamic_tile_property_and_layer_parity(self):
        """GEO-0009/F: dynamic MVT must emit the same layer-per-class
        structure and property allowlist (public_id + name) as the
        static build — not raw entity_id-only rows."""
        import json as _json
        eid = str(uuid.uuid4())
        gvid = str(uuid.uuid4())
        pub = f"mer:entity/{eid}"
        self.conn.execute(
            "INSERT INTO entities (entity_id, entity_class, public_id)"
            " VALUES (%s,'place',%s)", (eid, pub))
        self.conn.execute(
            "INSERT INTO geometry_versions (geometry_version_id,"
            " entity_id, geom, geom_type, crs_status, validity,"
            " created_by) VALUES (%s,%s,"
            " ST_GeomFromText('POINT(-75.0 40.0)',4326),'Point',"
            " 'resolved','valid','test')", (gvid, eid))
        self.conn.execute(
            "INSERT INTO assertions (subject_type, subject_id,"
            " predicate, value, origin_type, created_by)"
            " VALUES ('entity',%s,'name',%s::jsonb,'process','test')",
            (eid, _json.dumps("Testville")))
        manifest = {"canonical_state": {eid: {"geometry_versions": [
            {"geometry_version_id": gvid, "validity": "valid",
             "valid_from": None, "valid_to": None}]}}}
        self.conn.execute(
            "INSERT INTO releases (release_id, release_key, version,"
            " status, manifest, manifest_sha256, licence_domains)"
            " VALUES (gen_random_uuid(),'rel-dyn-parity',2,'built',"
            " %s,%s,'{}')",
            (_json.dumps(manifest), "0" * 64))
        self.conn.commit()
        # z0 tile covers the whole world — the point is inside
        r = self.client.get("/dynamic/rel-dyn-parity/place/0/0/0.mvt")
        self.assertEqual(r.status_code, 200)
        self.assertGreater(len(r.content), 0)
        # allowlisted properties present as MVT strings
        self.assertIn(b"Testville", r.content)
        self.assertIn(pub.encode(), r.content)
        # internal entity_id must not leak as a tile property key
        self.assertNotIn(b"entity_id", r.content)


if __name__ == "__main__":
    unittest.main()
