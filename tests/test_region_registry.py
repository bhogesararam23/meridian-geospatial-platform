"""GEO-0011 M9-K: region registry, subset packages, independent
activation. Real PostGIS + real (synthetic) PMTiles/COG artifacts."""
import hashlib
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from db_util import requires_pg, truncate_canonical, fresh_conn  # noqa: E402
from test_region_subset import make_pmtiles  # noqa: E402

CH = {"west": 8.6, "south": 46.6, "east": 9.3, "north": 47.1}   # inside the raster (UTM32 x 450-570 km ≈ 8.3-9.9°E)
JP = {"west": 129.0, "south": 31.0, "east": 146.0, "north": 46.0}


def _sha(p) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


@requires_pg
class RegionRegistryTest(unittest.TestCase):
    def setUp(self):
        import numpy as np
        import rasterio
        from rasterio.transform import from_origin
        from rasterio.warp import transform_bounds
        from meridian.storage import LocalStore
        self.conn = fresh_conn()
        truncate_canonical(self.conn)
        self.conn.execute("TRUNCATE region_releases, regions CASCADE")
        self.conn.commit()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.store = LocalStore(root / "store")
        self.vec = root / "world.pmtiles"
        self.vec_tiles = make_pmtiles(self.vec, zooms=(0, 1, 2, 3, 4))
        self.cog = root / "swiss.tif"
        with rasterio.open(
                self.cog, "w", driver="GTiff", width=1200, height=1200,
                count=1, dtype="int16", crs="EPSG:32632", nodata=-32768,
                transform=from_origin(450000, 5250000, 100, 100)) as d:
            d.write((np.arange(1200 * 1200) % 3000).astype("int16")
                    .reshape(1, 1200, 1200))
        b = transform_bounds("EPSG:32632", "EPSG:4326", 450000, 5130000,
                             570000, 5250000)
        self.cog_bounds = {"west": b[0], "south": b[1], "east": b[2],
                           "north": b[3]}
        self._seed()

    def tearDown(self):
        self.conn.close()

    def _seed(self):
        c = self.conn
        c.execute("INSERT INTO sources (source_id, record)"
                  " VALUES ('src-r','{}') ON CONFLICT DO NOTHING")
        c.execute("INSERT INTO datasets (dataset_id, provider_id, record)"
                  " VALUES ('ds-r','src-r','{}') ON CONFLICT DO NOTHING")
        rel = c.execute(
            "INSERT INTO releases (release_key, version, status, scope,"
            " manifest, manifest_sha256, licence_domains)"
            " VALUES ('rel-t',1,'active','{}','{}','x','{open}')"
            " RETURNING release_id").fetchone()[0]
        c.execute(
            "INSERT INTO tile_tilesets (tileset_key, release_id,"
            " matrix_id, min_zoom, max_zoom, status, pmtiles_locator,"
            " pmtiles_sha256, tile_count, manifest, created_by)"
            " VALUES ('vec-world',%s,'webmerc',0,4,'active',%s,%s,%s,"
            " %s::jsonb,'t')",
            (rel, self.vec.as_uri(), _sha(self.vec), self.vec_tiles,
             json.dumps({"bounds": {"west": -180, "south": -85,
                                    "east": 180, "north": 85}})))
        aid = c.execute(
            "INSERT INTO raster_assets (asset_key, dataset_id, status,"
            " cog_locator, cog_sha256, cog_size_bytes, metadata,"
            " licence_domains, attribution, created_by)"
            " VALUES ('dem/v1','ds-r','published',%s,%s,%s,%s::jsonb,"
            " '{open}','Attr','t') RETURNING asset_id",
            (self.cog.as_uri(), _sha(self.cog), self.cog.stat().st_size,
             json.dumps({"bounds": self.cog_bounds}))).fetchone()[0]
        c.execute(
            "INSERT INTO raster_tilesets (tileset_key, asset_id, min_zoom,"
            " max_zoom, status, config, manifest, created_by) VALUES"
            " ('dem-ts',%s,8,14,'active','{}','{}'::jsonb,'t')", (aid,))
        c.commit()

    def _reg(self):
        from meridian.region import registry
        registry.define_region(self.conn, "ch", "Switzerland",
                               list(CH.values()), ["CH"])
        registry.define_region(self.conn, "jp", "Japan",
                               list(JP.values()), ["JP"])
        return registry

    # ---- definition ----

    def test_define_validates_and_is_immutable(self):
        from meridian.region import registry
        from meridian.region.registry import RegionError
        for bad in [("Bad Id", CH), ("ok", {"west": 5, "south": 1,
                                             "east": 3, "north": 2})]:
            with self.assertRaises((RegionError, ValueError)):
                registry.define_region(self.conn, bad[0], "x", bad[1])
        self.assertTrue(registry.define_region(
            self.conn, "ch", "n", CH)["created"])
        self.assertFalse(registry.define_region(
            self.conn, "ch", "n", CH)["created"])           # idempotent
        with self.assertRaises(RegionError):                 # changed
            registry.define_region(self.conn, "ch", "n", JP)
        with self.assertRaises(RegionError):
            registry.define_region(self.conn, "x1", "n", CH, ["CHE"])

    # ---- subset build ----

    def test_release_is_spatially_subset_and_deep_verified(self):
        from meridian.region import package as pkg
        reg = self._reg()
        r = reg.build_release(self.conn, "ch", store=self.store)
        self.assertEqual(r["version"], 1)
        self.assertEqual(r["status"], "built")
        man = self.conn.execute(
            "SELECT manifest FROM region_releases WHERE release_id=%s",
            (r["release_id"],)).fetchone()[0]
        self.assertEqual(man["schema_version"], "2.0")
        self.assertTrue(man["subset"])
        by = {c["kind"]: c for c in man["contents"]}
        v, rc = by["vector_tiles"], by["raster_cog"]
        self.assertLess(v["tile_count"], v["source_tile_count"])
        self.assertEqual(v["source_sha256"], _sha(self.vec))
        self.assertLess(rc["pixels"], rc["source_pixels"])
        self.assertEqual(rc["source_sha256"], _sha(self.cog))
        pth = self.store._path(f"regionpkgs/{r['package_sha256']}.mrregion")
        self.assertTrue(pkg.verify_package(pth, deep=True)["ok"])
        self.assertEqual(r["source_versions"]["vector"][0]["id"],
                         "vec-world")

    def test_region_without_overlapping_artifacts_is_refused(self):
        from meridian.region.registry import RegionError
        reg = self._reg()
        reg.define_region(self.conn, "arctic", "A", [-10, 70, 10, 80])
        r = reg.build_release(self.conn, "arctic", store=self.store,
                              include=("vector",))     # world tiles overlap
        self.assertGreater(r["entries"], 0)
        with self.assertRaises(ValueError):
            reg.build_release(self.conn, "jp", store=self.store,
                              include=("raster",))     # swiss COG only

    def test_deep_verify_catches_a_package_that_was_not_subset(self):
        from meridian.region import package as pkg
        reg = self._reg()
        r = reg.build_release(self.conn, "ch", store=self.store)
        src = self.store._path(f"regionpkgs/{r['package_sha256']}.mrregion")
        bad = Path(self.tmp.name) / "bad.mrregion"
        man = pkg.load_manifest(src)
        with zipfile.ZipFile(bad, "w") as zf:
            for c in man["contents"]:
                if c["kind"] == "vector_tiles":
                    data = self.vec.read_bytes()          # WHOLE archive
                    c["sha256"] = hashlib.sha256(data).hexdigest()
                    c["size_bytes"] = len(data)
                    zf.writestr(c["arcname"], data)
                else:
                    with zipfile.ZipFile(src) as z0:
                        zf.writestr(c["arcname"], z0.read(c["arcname"]))
            zf.writestr(pkg.MANIFEST_NAME, json.dumps(man))
        shallow = pkg.verify_package(bad, deep=False)
        deep = pkg.verify_package(bad, deep=True)
        self.assertTrue(shallow["ok"])                    # hashes agree…
        self.assertFalse(deep["ok"])                      # …subsetting does not
        self.assertTrue(any("outside region bounds" in e or "tile_count" in e
                            for e in deep["errors"]), deep["errors"])

    # ---- activation ----

    def test_regions_activate_and_roll_back_independently(self):
        from meridian.region.registry import RegionError
        reg = self._reg()
        ch1 = reg.build_release(self.conn, "ch", store=self.store,
                                include=("vector",))
        jp1 = reg.build_release(self.conn, "jp", store=self.store,
                                include=("vector",))
        reg.activate_release(self.conn, ch1["release_id"])
        reg.activate_release(self.conn, jp1["release_id"])
        ch2 = reg.build_release(self.conn, "ch", store=self.store)
        self.assertEqual(ch2["version"], 2)
        reg.activate_release(self.conn, ch2["release_id"], reason="more")
        st = {(r["region_id"], r["version"]): r["status"]
              for r in self._all()}
        self.assertEqual(st[("ch", 1)], "retired")
        self.assertEqual(st[("ch", 2)], "active")
        self.assertEqual(st[("jp", 1)], "active")          # untouched
        reg.activate_release(self.conn, ch1["release_id"],
                             reason="rollback")
        self.assertEqual(reg.active_release(self.conn, "ch")["version"], 1)
        self.assertEqual(reg.active_release(self.conn, "jp")["version"], 1)
        again = reg.activate_release(self.conn, ch1["release_id"])
        self.assertTrue(again["idempotent_replay"])
        with self.assertRaises(RegionError):
            reg.activate_release(self.conn, "00000000-0000-0000-0000-0000"
                                 "00000000")

    def _all(self):
        return [{"region_id": r[0], "version": r[1], "status": r[2]}
                for r in self.conn.execute(
                    "SELECT region_id, version, status FROM region_releases"
                ).fetchall()]

    def test_corrupted_stored_package_is_refused(self):
        from meridian.region.registry import RegionError
        reg = self._reg()
        r = reg.build_release(self.conn, "ch", store=self.store)
        p = self.store._path(f"regionpkgs/{r['package_sha256']}.mrregion")
        p.write_bytes(p.read_bytes()[:-10] + b"CORRUPTED!")
        with self.assertRaises(RegionError) as cm:
            reg.activate_release(self.conn, r["release_id"])
        self.assertIn("checksum mismatch", str(cm.exception))
        self.assertIsNone(reg.active_release(self.conn, "ch"))

    def test_db_allows_one_active_release_per_region(self):
        import psycopg
        reg = self._reg()
        a = reg.build_release(self.conn, "ch", store=self.store,
                              include=("vector",))
        b = reg.build_release(self.conn, "ch", store=self.store,
                              include=("vector",))
        reg.activate_release(self.conn, a["release_id"])
        with self.assertRaises(psycopg.errors.UniqueViolation):
            self.conn.execute(
                "UPDATE region_releases SET status='active' WHERE"
                " release_id=%s", (b["release_id"],))
        self.conn.rollback()

    # ---- staleness ----

    def test_identical_bytes_under_a_new_key_are_not_stale(self):
        """A rebuild that yields the same archive (new tileset key, same
        sha256) must not invalidate regional packages."""
        reg = self._reg()
        r = reg.build_release(self.conn, "ch", store=self.store,
                              include=("vector",))
        reg.activate_release(self.conn, r["release_id"])
        self.conn.execute("UPDATE tile_tilesets SET tileset_key="
                          "'vec-world-v2' WHERE tileset_key='vec-world'")
        self.conn.commit()
        ch = [x for x in reg.list_regions(self.conn)
              if x["region_id"] == "ch"][0]
        self.assertEqual(ch["state"], "current", ch.get("stale_reasons"))

    def test_staleness_follows_the_active_sources(self):
        reg = self._reg()
        r = reg.build_release(self.conn, "ch", store=self.store)
        reg.activate_release(self.conn, r["release_id"])
        ch = [x for x in reg.list_regions(self.conn)
              if x["region_id"] == "ch"][0]
        self.assertEqual(ch["state"], "current")
        self.assertEqual([x["state"] for x in reg.list_regions(self.conn)
                          if x["region_id"] == "jp"], ["unreleased"])
        self.conn.execute("UPDATE tile_tilesets SET pmtiles_sha256='f'||"
                          "substr(pmtiles_sha256,2) WHERE"
                          " tileset_key='vec-world'")
        self.conn.commit()
        ch = [x for x in reg.list_regions(self.conn)
              if x["region_id"] == "ch"][0]
        self.assertEqual(ch["state"], "stale")
        self.assertIn("was rebuilt", ch["stale_reasons"][0])
        self.conn.execute("UPDATE raster_tilesets SET status='retired'")
        self.conn.commit()
        ch = [x for x in reg.list_regions(self.conn)
              if x["region_id"] == "ch"][0]
        self.assertTrue(any("no longer active" in x
                            for x in ch["stale_reasons"]))


@requires_pg
class RegionGatewayTest(RegionRegistryTest):
    """HTTP surface: scope, listing, detail, package download."""

    def test_endpoints(self):
        import os
        os.environ["MERIDIAN_ADMIN_TOKEN"] = "test-admin"
        from fastapi.testclient import TestClient
        from meridian.gateway import auth, server
        full = auth.create_key(self.conn, actor="t",
                               scopes=list(auth.SCOPES), environment="dev",
                               rate_limit_rpm=10000)["api_key"]
        nodata = auth.create_key(self.conn, actor="t",
                                 scopes=["search:read"], environment="dev",
                                 rate_limit_rpm=10000)["api_key"]
        c = TestClient(server.app)
        h = {"Authorization": f"Bearer {full}"}
        self.assertEqual(c.get("/v1/data/regions").status_code, 401)
        self.assertEqual(c.get("/v1/data/regions", headers={
            "Authorization": f"Bearer {nodata}"}).status_code, 403)
        reg = self._reg()
        body = c.get("/v1/data/regions", headers=h).json()
        self.assertEqual({r["region_id"]: r["state"]
                          for r in body["regions"]},
                         {"ch": "unreleased", "jp": "unreleased"})
        self.assertEqual(c.get("/v1/data/regions/ch/package",
                               headers=h).status_code, 404)
        self.assertEqual(c.get("/v1/data/regions/nope",
                               headers=h).status_code, 404)
        r = reg.build_release(self.conn, "ch", store=self.store)
        reg.activate_release(self.conn, r["release_id"])
        det = c.get("/v1/data/regions/ch", headers=h).json()
        self.assertEqual(det["state"], "current")
        self.assertEqual(det["releases"][0]["status"], "active")
        self.assertNotIn("locator", json.dumps(det))      # stays server-side
        pk = c.get("/v1/data/regions/ch/package", headers=h)
        self.assertEqual(pk.status_code, 200)
        self.assertEqual(hashlib.sha256(pk.content).hexdigest(),
                         pk.headers["x-checksum-sha256"])
        self.assertEqual(pk.headers["x-checksum-sha256"],
                         r["package_sha256"])


if __name__ == "__main__":
    unittest.main()
