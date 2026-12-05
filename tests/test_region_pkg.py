"""GEO-0011 M9-K: .mrregion package build + verify. DB-backed; seeds
minimal release/tile/raster rows on the scratch DB."""
import hashlib
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from tests.db_util import requires_pg, fresh_conn, truncate_canonical
from meridian.region import package as rp

BOUNDS = {"west": 7.0, "south": 46.0, "east": 9.0, "north": 47.0}
FAR_BOUNDS = {"west": -120.0, "south": 30.0, "east": -110.0,
              "north": 40.0}


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


@requires_pg
class RegionPackageTest(unittest.TestCase):
    def setUp(self):
        self.conn = fresh_conn()
        truncate_canonical(self.conn)
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        (root / "a.pmtiles").write_bytes(b"PMTILES-DUMMY" * 100)
        (root / "b.tif").write_bytes(b"COG-DUMMY" * 100)
        self.out = root / "r.mrregion"
        self._seed()

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def _seed(self):
        c = self.conn
        c.execute("INSERT INTO sources (source_id, record)"
                  " VALUES ('src-r','{}') ON CONFLICT DO NOTHING")
        c.execute("INSERT INTO datasets (dataset_id, provider_id, record)"
                  " VALUES ('ds-r','src-r','{}') ON CONFLICT DO NOTHING")
        self.rel_id = c.execute(
            "INSERT INTO releases (release_key, version, status, scope,"
            " manifest, manifest_sha256, licence_domains)"
            " VALUES ('rel-test',1,'active','{}','{}','x','{open}')"
            " RETURNING release_id").fetchone()[0]
        vec = Path(self.tmp.name) / "a.pmtiles"
        ras = Path(self.tmp.name) / "b.tif"
        c.execute(
            "INSERT INTO tile_tilesets (tileset_key, release_id,"
            " matrix_id, min_zoom, max_zoom, status, pmtiles_locator,"
            " pmtiles_sha256, tile_count, manifest, created_by)"
            " VALUES ('vec-test',%s,'webmerc',0,8,'active',%s,%s,1,"
            " %s::jsonb,'t')",
            (self.rel_id, vec.as_uri(), _sha(vec.read_bytes()),
             json.dumps({"bounds": BOUNDS})))
        self.asset_id = c.execute(
            "INSERT INTO raster_assets (asset_key, dataset_id, status,"
            " cog_locator, cog_sha256, cog_size_bytes, metadata,"
            " licence_domains, attribution, created_by)"
            " VALUES ('ras/v1','ds-r','published',%s,%s,%s,"
            " %s::jsonb,'{open}','TestAttr','t') RETURNING asset_id",
            (ras.as_uri(), _sha(ras.read_bytes()), ras.stat().st_size,
             json.dumps({"bounds": BOUNDS}))).fetchone()[0]
        c.execute(
            "INSERT INTO raster_tilesets (tileset_key, asset_id,"
            " min_zoom, max_zoom, status, config, manifest, created_by)"
            " VALUES ('rast-test',%s,8,14,'active','{}','{}'::jsonb,'t')",
            (self.asset_id,))
        c.commit()

    def test_build_and_verify_roundtrip(self):
        m = rp.build_region(self.conn, region_id="r1", name="R1",
                            bounds=BOUNDS, out_path=self.out)
        self.assertEqual(len(m["contents"]), 2)
        kinds = {c["kind"] for c in m["contents"]}
        self.assertEqual(kinds, {"vector_tiles", "raster_cog"})
        res = rp.verify_package(self.out)
        self.assertTrue(res["ok"], res["errors"])
        self.assertEqual(res["entries"], 2)
        with zipfile.ZipFile(self.out) as zf:
            self.assertIn("manifest.json", zf.namelist())
            self.assertIn("vector/vec-test.pmtiles", zf.namelist())
            self.assertIn("raster/rast-test.tif", zf.namelist())

    def test_bounds_filter_excludes_far_artifacts(self):
        # move raster bounds far away → only vector ships
        self.conn.execute(
            "UPDATE raster_assets SET metadata ="
            " %s::jsonb WHERE asset_id=%s",
            (json.dumps({"bounds": FAR_BOUNDS}), self.asset_id))
        self.conn.commit()
        m = rp.build_region(self.conn, region_id="r2", name="R2",
                            bounds=BOUNDS, out_path=self.out)
        self.assertEqual(len(m["contents"]), 1)
        self.assertEqual(m["contents"][0]["kind"], "vector_tiles")

    def test_no_matching_artifacts_raises(self):
        self.conn.execute(
            "UPDATE raster_assets SET metadata ="
            " %s::jsonb WHERE asset_id=%s",
            (json.dumps({"bounds": FAR_BOUNDS}), self.asset_id))
        self.conn.execute(
            "UPDATE tile_tilesets SET manifest ="
            " %s::jsonb WHERE tileset_key='vec-test'",
            (json.dumps({"bounds": FAR_BOUNDS}),))
        self.conn.commit()
        with self.assertRaises(ValueError):
            rp.build_region(self.conn, region_id="r3", name="R3",
                            bounds=BOUNDS, out_path=self.out)

    def test_verify_detects_corruption(self):
        rp.build_region(self.conn, region_id="r4", name="R4",
                        bounds=BOUNDS, out_path=self.out)
        # corrupt one member in place
        with zipfile.ZipFile(self.out, "a") as zf:
            zf.writestr("vector/vec-test.pmtiles", b"CORRUPTED")
        res = rp.verify_package(self.out)
        self.assertFalse(res["ok"])
        self.assertTrue(any("vec-test" in e for e in res["errors"]))

    def test_verify_missing_member(self):
        rp.build_region(self.conn, region_id="r5", name="R5",
                        bounds=BOUNDS, out_path=self.out)
        # rewrite zip without the raster member but keep manifest
        tmp2 = Path(self.tmp.name) / "stripped.mrregion"
        with zipfile.ZipFile(self.out) as zin, \
                zipfile.ZipFile(tmp2, "w") as zout:
            for n in zin.namelist():
                if n != "raster/rast-test.tif":
                    zout.writestr(n, zin.read(n))
        res = rp.verify_package(tmp2)
        self.assertFalse(res["ok"])
        self.assertTrue(any("missing" in e for e in res["errors"]))


if __name__ == "__main__":
    unittest.main()
