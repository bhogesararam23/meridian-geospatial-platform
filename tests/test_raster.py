"""M7 raster subsystem tests — service lifecycle + tile rendering.
DB tests skip without PostGIS; pure cog/stac tests always run."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np
import rasterio
from rasterio.transform import from_origin

from meridian.raster import cog as rcog
from meridian.raster.stac import asset_to_stac_item
from meridian.raster.service import (RasterService, RasterError,
                                     build_metadata, gdal_path_for_locator,
                                     gdal_path_for_source)
from meridian.storage import LocalStore, content_key, open_store

from db_util import requires_pg


def _eligible_card(dataset_id: str) -> dict:
    return {
        "schema_version": "1.0",
        "dataset_id": dataset_id,
        "provider_id": "test-prov",
        "title": "T",
        "category": "elevation",
        "coverage": {"type": "global"},
        "access": {
            "landing_page": "https://example.com/ds",
            "download_urls": [{"url": "https://example.com/a.tif",
                               "format": "tif", "access": "direct"}],
            "formats": ["tif"],
            "access_mechanism": "direct_download",
            "auth_required": "none",
            "availability": "available",
        },
        "licence": {
            "name": "CC0", "spdx_id": "CC0-1.0",
            "licence_url": "https://creativecommons.org/publicdomain/zero/1.0/",
            "scope": "dataset",
            "attribution": "unit test",
            "permissions": {"redistribution": "yes", "modification": "yes",
                            "commercial_use": "yes", "share_alike": "no"},
            "database_rights": "none_identified",
            "restrictions": [],
            "verification": {"status": "verified", "method": "t",
                             "evaluated_at": "2026-12-02"},
        },
        "licence_domain": "open",
        "evaluation_status": "verified",
        "admission_status": "accepted",
        "evidence": [{"url": "https://example.com/lic", "supports": ["licence"],
                      "checked_at": "2026-12-02", "result": "ok"}],
    }


def _write_eligible_cards(datasets_dir: Path, dataset_ids) -> None:
    datasets_dir.mkdir(parents=True, exist_ok=True)
    for did in dataset_ids:
        (datasets_dir / f"{did}.json").write_text(
            json.dumps(_eligible_card(did)), encoding="utf-8")


def _write_geotiff(path: str, *, crs="EPSG:4326", bands=1,
                   dtype="float32", size=(32, 32), nodata=-9999.0,
                   left=-122.5, top=37.8, res=0.01, tiled=True):
    h, w = size
    data = np.random.RandomState(42).rand(bands, h, w).astype(dtype)
    if dtype.startswith("float") or dtype.startswith("int"):
        data = (data * 1000).astype(dtype)
        if nodata is not None:
            data[:, :4, :4] = nodata
    transform = from_origin(left, top, res, res)
    profile = dict(driver="GTiff", height=h, width=w, count=bands,
                   dtype=dtype, crs=crs, transform=transform,
                   nodata=nodata, tiled=tiled, blockxsize=16,
                   blockysize=16, compress="deflate")
    with rasterio.open(path, "w", **profile) as ds:
        for i in range(bands):
            ds.write(data[i], i + 1)
            ds.set_band_description(i + 1, f"band{i + 1}")
    return path


class CogTests(unittest.TestCase):
    def test_inspect_and_validate_local(self):
        with tempfile.TemporaryDirectory() as td:
            p = _write_geotiff(str(Path(td) / "in.tif"))
            info = rcog.inspect(p)
            self.assertEqual(info["width"], 32)
            self.assertEqual(info["band_count"], 1)
            self.assertEqual(info["crs_epsg"], 4326)
            rep = rcog.validate_cog(p)
            self.assertIsInstance(rep["ok"], bool)
            self.assertTrue(rep["checks"])

    def test_convert_to_cog(self):
        with tempfile.TemporaryDirectory() as td:
            src = _write_geotiff(str(Path(td) / "plain.tif"), tiled=False)
            dst = str(Path(td) / "out.tif")
            rep = rcog.convert_to_cog(src, dst)
            self.assertTrue(rep["ok"], rep)
            info = rcog.inspect(dst)
            self.assertEqual(info["width"], 32)

    def test_window_for_bounds(self):
        with tempfile.TemporaryDirectory() as td:
            p = _write_geotiff(str(Path(td) / "in.tif"))
            out = rcog.window_for_bounds(p, -122.5, 37.79, -122.2, 37.83,
                                         out_size=16)
            self.assertFalse(out.get("empty"))
            self.assertEqual(out["data"].shape[-1], 16)
            self.assertEqual(out["data"].shape[-2], 16)

    def test_window_outside_returns_empty(self):
        with tempfile.TemporaryDirectory() as td:
            p = _write_geotiff(str(Path(td) / "in.tif"))
            out = rcog.window_for_bounds(p, 0.0, 0.0, 1.0, 1.0,
                                         out_size=16)
            self.assertTrue(out.get("empty"))

    def test_plan_windows_bounded(self):
        plan = rcog.plan_windows(
            -75.6, 38.4, -75.0, 39.0, tile_deg=0.25)
        self.assertTrue(plan["ok"])
        self.assertEqual(plan["nx"], 3)
        self.assertEqual(plan["ny"], 3)
        self.assertEqual(plan["count"], 9)
        self.assertEqual(plan["windows"][0]["west"], -75.6)
        bad = rcog.plan_windows(
            -180, -90, 180, 90, tile_deg=0.1, max_windows=100)
        self.assertFalse(bad["ok"])
        self.assertEqual(bad["count"], 0)


class MetadataTests(unittest.TestCase):
    def test_build_metadata_schema(self):
        with tempfile.TemporaryDirectory() as td:
            p = _write_geotiff(str(Path(td) / "m.tif"))
            meta = build_metadata(p, source={"kind": "test"})
            self.assertEqual(meta["schema_version"],
                             "meridian.raster/1.0")
            self.assertIn("west", meta["bounds"])
            self.assertEqual(meta["band_count"], 1)
            self.assertEqual(meta["source"]["kind"], "test")
            self.assertIn("gdal", meta["processing"]["rasterio"])

    def test_stac_item(self):
        with tempfile.TemporaryDirectory() as td:
            p = _write_geotiff(str(Path(td) / "s.tif"))
            meta = build_metadata(p)
            item = asset_to_stac_item({
                "asset_id": "00000000-0000-0000-0000-000000000001",
                "asset_key": "k", "dataset_id": "d",
                "collection_id": "c", "version": 1, "status": "validated",
                "cog_locator": "file:///tmp/x.tif",
                "cog_sha256": "0" * 64, "cog_size_bytes": 1,
                "metadata": meta, "attribution": "test",
                "licence_domains": ["test"]})
            self.assertEqual(item["type"], "Feature")
            self.assertEqual(item["stac_version"][:1], "1")


class GdalPathTests(unittest.TestCase):
    def test_https_to_vsicurl(self):
        self.assertEqual(
            gdal_path_for_source("https://example.com/a.tif"),
            "/vsicurl/https://example.com/a.tif")
        self.assertEqual(gdal_path_for_source("/vsicurl/x.tif"),
                         "/vsicurl/x.tif")

    def test_s3_locator_resolution(self):
        os.environ["MERIDIAN_S3_ENDPOINT"] = "http://127.0.0.1:59999"
        try:
            self.assertEqual(
                gdal_path_for_locator("s3://bkt/pre/f.tif"),
                "/vsicurl/http://127.0.0.1:59999/bkt/pre/f.tif")
        finally:
            del os.environ["MERIDIAN_S3_ENDPOINT"]


@requires_pg
class RasterServiceDbTests(unittest.TestCase):
    def setUp(self):
        from meridian.db import connect
        self.conn = connect()
        from db_util import truncate_canonical
        truncate_canonical(self.conn)
        self.store = LocalStore(Path(tempfile.mkdtemp(prefix="rst-")))
        self.td = tempfile.TemporaryDirectory()
        root = Path(self.td.name)
        self.ds_dir = root / "datasets"
        self.arc_root = root / "archive"
        _write_eligible_cards(self.ds_dir, [
            "test-ds", "test-ds2", "d", "render-ds", "render-ds2",
            "bound-ds", "cfg-ds", "api-ds",
        ])
        self.svc = RasterService(self.conn, actor="test",
                                 store=self.store,
                                 datasets_dir=self.ds_dir,
                                 archive_root=self.arc_root)
        self.tif = _write_geotiff(str(root / "asset.tif"))

    def tearDown(self):
        self.conn.close()
        self.td.cleanup()

    def test_ingest_validate_activate(self):
        res = self.svc.ingest(self.tif, dataset_id="test-ds",
                              asset_key="test/asset/v1",
                              licence_domains=["open"],
                              attribution="unit test",
                              source_meta={"kind": "synthetic"})
        self.assertEqual(res["status"], "validated")
        aid = res["asset_id"]
        a = self.svc.get_asset(aid)
        self.assertEqual(a["status"], "validated")
        self.assertEqual(a["licence_domains"], ["open"])
        snap = a["metadata"]["source"]["source_snapshot"]
        self.assertEqual(len(snap["sha256"]), 64)
        self.assertTrue(Path(snap["archive_path"]).is_file())
        self.assertTrue(a["cog_locator"].startswith("file://")
                        or a["cog_locator"].startswith("data"))

        ts = self.svc.register_tileset(
            aid, "test-asset-tiles", {"bands": [1], "format": "png",
                                      "tile_size": 128},
            min_zoom=0, max_zoom=10)
        self.assertEqual(ts["status"], "built")
        act = self.svc.activate_tileset("test-asset-tiles")
        self.assertEqual(act["status"], "active")
        a2 = self.svc.get_asset(aid)
        self.assertEqual(a2["status"], "published")
        got = self.svc.get_tileset("test-asset-tiles")
        self.assertEqual(got["status"], "active")
        self.assertEqual(got["generation"], 1)

    def test_ingest_idempotent_replay(self):
        kw = dict(dataset_id="test-ds2", asset_key="test/dup/v1")
        r1 = self.svc.ingest(self.tif, **kw)
        r2 = self.svc.ingest(self.tif, **kw)
        self.assertEqual(r1["asset_id"], r2["asset_id"])

    def test_second_version_new_row(self):
        r1 = self.svc.ingest(self.tif, dataset_id="d", asset_key="k/v1")
        r2 = self.svc.ingest(self.tif, dataset_id="d", asset_key="k/v2",
                             version=2)
        self.assertNotEqual(r1["asset_id"], r2["asset_id"])

    def test_tileset_retire_on_new_generation(self):
        res = self.svc.ingest(self.tif, dataset_id="d",
                              asset_key="t/retire")
        aid = res["asset_id"]
        self.svc.register_tileset(aid, "t-retire",
                                  {"format": "png"}, 0, 10, generation=1)
        self.svc.activate_tileset("t-retire", generation=1)
        self.svc.register_tileset(aid, "t-retire",
                                  {"format": "png"}, 0, 12, generation=2)
        self.svc.activate_tileset("t-retire", generation=2)
        ts = [t for t in self.svc.list_tilesets()
              if t["tileset_key"] == "t-retire"]
        by_gen = {t["generation"]: t["status"] for t in ts}
        self.assertEqual(by_gen[1], "retired")
        self.assertEqual(by_gen[2], "active")

    def test_render_tile_png(self):
        """End-to-end: ingest -> activate -> render a covering tile."""
        res = self.svc.ingest(self.tif, dataset_id="render-ds",
                              asset_key="render/a1")
        self.svc.register_tileset(
            res["asset_id"], "render-tiles",
            {"bands": [1], "format": "png", "tile_size": 64},
            min_zoom=0, max_zoom=10)
        self.svc.activate_tileset("render-tiles")
        ts = self.svc.get_tileset("render-tiles")
        # import lazily so server module deps don't break headless runs
        from meridian.raster.server import _render_tile
        # z10 x=164 y=396 covers lon -122.5..-122.15, lat ~37.6 (asset bbox)
        data = _render_tile(ts, 10, 164, 396, "png")
        self.assertTrue(data[:4] == b"\x89PNG")

    def test_render_tile_outside_bounds_404(self):
        """A tile far from the asset bbox must 404, not render."""
        res = self.svc.ingest(self.tif, dataset_id="render-ds2",
                              asset_key="render/a2")
        self.svc.register_tileset(
            res["asset_id"], "render-tiles2",
            {"bands": [1], "format": "png"}, 0, 10)
        self.svc.activate_tileset("render-tiles2")
        ts = self.svc.get_tileset("render-tiles2")
        from meridian.raster.server import _render_tile
        from fastapi import HTTPException
        # z10 x=0 y=511 -> lon ~-180..-179.6, far west of SF bbox
        with self.assertRaises(HTTPException) as cm:
            _render_tile(ts, 10, 0, 511, "png")
        self.assertEqual(cm.exception.status_code, 404)


    def test_render_concurrency_bounded(self):
        """Cold-cache burst: at most _RENDER_SLOTS renders run at once;
        the rest queue instead of stampeding the CPU pool (GEO-0011 F).
        Distinct cache keys are forced via patched render_key so every
        request misses and reaches the render path."""
        import threading
        import time
        import types
        import meridian.raster.server as srv
        import meridian.raster.cache as rcache

        res = self.svc.ingest(self.tif, dataset_id="bound-ds",
                              asset_key="bound/a1")
        self.svc.register_tileset(
            res["asset_id"], "bound-tiles",
            {"bands": [1], "format": "png", "tile_size": 64}, 0, 10)
        self.svc.activate_tileset("bound-tiles")

        real_render = srv._render_tile
        real_key = rcache.render_key
        counter = {"n": 0}
        key_lock = threading.Lock()

        def unique_key(*a, **kw):
            with key_lock:
                counter["n"] += 1
                return f"test-bound-{counter['n']}"

        active = {"cur": 0, "max": 0}
        stat_lock = threading.Lock()

        def spy(ts, z, x, y, fmt):
            with stat_lock:
                active["cur"] += 1
                active["max"] = max(active["max"], active["cur"])
            try:
                time.sleep(0.2)
                return real_render(ts, z, x, y, fmt)
            finally:
                with stat_lock:
                    active["cur"] -= 1

        srv._render_tile = spy
        rcache.render_key = unique_key
        fake_req = types.SimpleNamespace(headers={})
        try:
            errors = []

            def hit():
                try:
                    srv.raster_tile("bound-tiles", 10, 164, 396, "png",
                                    fake_req)
                except Exception as exc:  # noqa: BLE001
                    errors.append(exc)

            threads = [threading.Thread(target=hit) for _ in range(8)]
            for t in threads:
                t.start()
            for t in threads:
                t.join(30)
            self.assertEqual(errors, [])
            self.assertLessEqual(active["max"], srv._RENDER_SLOTS)
            self.assertGreaterEqual(active["max"], 2)
        finally:
            srv._render_tile = real_render
            rcache.render_key = real_key

    def test_tileset_config_validation(self):
        """Invalid serving configs are rejected at registration with
        clear errors — never silently at render time."""
        res = self.svc.ingest(self.tif, dataset_id="cfg-ds",
                              asset_key="cfg/a1")
        aid = res["asset_id"]
        for bad_cfg, frag in [
            ({"format": "gif"}, "format"),
            ({"resampling": "bogus"}, "resampling"),
            ({"colormap": "neon"}, "colormap"),
            ({"bands": [9]}, "band"),
            ({"bands": [1, 2, 3, 4]}, "band"),
            ({"bands": "1"}, "bands"),
            ({"tile_size": 8}, "tile_size"),
            ({"format": "terrarium", "bands": [1]}, None),  # valid!
        ]:
            if frag is None:
                continue
            with self.assertRaises(RasterError, msg=str(bad_cfg)) as cm:
                self.svc.register_tileset(
                    aid, f"cfg-{frag}-{len(str(bad_cfg))}", bad_cfg, 0, 5)
            self.assertIn(frag, str(cm.exception).lower())
        # terrarium single-band is accepted
        ok = self.svc.register_tileset(
            aid, "cfg-terrarium-ok",
            {"format": "terrarium", "bands": [1]}, 0, 5)
        self.assertEqual(ok["status"], "built")
        # multi-band terrarium rejected
        with self.assertRaises(RasterError):
            self.svc.register_tileset(
                aid, "cfg-terr-multi",
                {"format": "terrarium", "bands": [1, 1]}, 0, 5)

    def test_server_routes(self):
        """FastAPI surface: assets, collections, STAC items, tiles."""
        from fastapi.testclient import TestClient
        res = self.svc.ingest(self.tif, dataset_id="api-ds",
                              asset_key="api/a1",
                              attribution="route test")
        self.svc.register_tileset(
            res["asset_id"], "api-tiles",
            {"bands": [1], "format": "png", "tile_size": 64}, 0, 10)
        self.svc.activate_tileset("api-tiles")
        from meridian.raster.server import app
        c = TestClient(app)
        r = c.get("/health")
        self.assertEqual(r.status_code, 200)
        r = c.get("/v1/raster/assets")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(any(a["asset_key"] == "api/a1"
                            for a in r.json()["assets"]))
        r = c.get(f"/v1/raster/assets/{res['asset_id']}")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["stac_item"]["type"], "Feature")
        r = c.get("/v1/raster/collections")
        self.assertTrue(any(x["id"] == "api-ds"
                            for x in r.json()["collections"]))
        r = c.get("/v1/raster/collections/api-ds/items")
        self.assertEqual(len(r.json()["items"]), 1)
        r = c.get("/v1/raster/tilesets")
        self.assertTrue(any(t["tileset_key"] == "api-tiles"
                            for t in r.json()["tilesets"]))
        # tile inside bbox (z10 x=164 y=396)
        r = c.get("/v1/raster/tilesets/api-tiles/10/164/396.png")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers["content-type"], "image/png")
        self.assertTrue(r.content[:4] == b"\x89PNG")
        self.assertIn("x-attribution", r.headers)
        # 304 on repeat with etag
        et = r.headers["etag"]
        r2 = c.get("/v1/raster/tilesets/api-tiles/10/164/396.png",
                   headers={"If-None-Match": et})
        self.assertEqual(r2.status_code, 304)
        # outside bbox -> 404
        r3 = c.get("/v1/raster/tilesets/api-tiles/10/0/511.png")
        self.assertEqual(r3.status_code, 404)
        # bad zoom -> 404
        r4 = c.get("/v1/raster/tilesets/api-tiles/15/164/396.png")
        self.assertEqual(r4.status_code, 404)


if __name__ == "__main__":
    unittest.main()
