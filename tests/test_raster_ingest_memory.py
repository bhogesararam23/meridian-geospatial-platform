"""Issue #30: raster ingest streams COGs; _download_bounded is windowed.

Works with issue #29 admission: ingest requires an eligible dataset card
and archives the source before COG publish.
"""
from __future__ import annotations

import json
import tempfile
import tracemalloc
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import rasterio
from rasterio.transform import from_origin
from rasterio.windows import Window

from meridian.raster.service import (RasterError, RasterService,
                                     _download_bounded, _require_temp_space)
from meridian.storage import LocalStore, sha256_file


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
            "attribution": "Test attribution",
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


def _write_card(datasets_dir: Path, dataset_id: str) -> None:
    datasets_dir.mkdir(parents=True, exist_ok=True)
    (datasets_dir / f"{dataset_id}.json").write_text(
        json.dumps(_eligible_card(dataset_id)), encoding="utf-8")


def _write_tiled_geotiff(path: str, *, size=(64, 64), dtype="uint8",
                         block=32, bands=1, seed=0):
    h, w = size
    transform = from_origin(-120.0, 40.0, 0.01, 0.01)
    profile = dict(driver="GTiff", height=h, width=w, count=bands,
                   dtype=dtype, crs="EPSG:4326", transform=transform,
                   tiled=True, blockxsize=block, blockysize=block,
                   compress="deflate", nodata=0)
    rng = np.random.RandomState(seed)
    with rasterio.open(path, "w", **profile) as ds:
        for i in range(bands):
            data = rng.randint(1, 200, size=(h, w), dtype=dtype)
            ds.write(data, i + 1)
            ds.set_band_description(i + 1, f"band{i + 1}")
    return path


def _write_sparse_large_geotiff(path: str, *, side=16384, block=256):
    """Sparse multi-hundred-MB GeoTIFF (logical size >= 256 MiB).

    Only a few blocks are written; unwritten tiles stay sparse/empty so
    creation stays fast while ``st_size`` / uncompressed footprint is large.
    """
    transform = from_origin(-180.0, 90.0, 0.01, 0.01)
    profile = dict(driver="GTiff", height=side, width=side, count=1,
                   dtype="uint8", crs="EPSG:4326", transform=transform,
                   tiled=True, blockxsize=block, blockysize=block,
                   compress="NONE", nodata=0, BIGTIFF="YES",
                   SPARSE_OK="TRUE")
    with rasterio.open(path, "w", **profile) as ds:
        patch = np.arange(block * block, dtype="uint8").reshape(block, block)
        ds.write(patch, 1, window=Window(0, 0, block, block))
        ds.write(patch, 1, window=Window(side - block, side - block,
                                       block, block))
        ds.set_band_description(1, "sparse")
    logical = side * side  # uint8, 1 band
    assert logical >= 256 * 1024 * 1024
    return path, logical


class RequireTempSpaceTest(unittest.TestCase):
    def test_ok_when_enough_free(self):
        with tempfile.TemporaryDirectory() as td:
            _require_temp_space(td, 1)

    def test_raises_when_short(self):
        with tempfile.TemporaryDirectory() as td:
            fake = mock.Mock(free=100, total=1000, used=900)
            with mock.patch("meridian.raster.service.shutil.disk_usage",
                            return_value=fake):
                with self.assertRaises(RasterError) as ctx:
                    _require_temp_space(td, 101)
            self.assertIn("insufficient temp space", str(ctx.exception))


class DownloadBoundedTest(unittest.TestCase):
    def test_windowed_copy_matches_source(self):
        with tempfile.TemporaryDirectory() as td:
            src = _write_tiled_geotiff(
                str(Path(td) / "in.tif"), size=(96, 80), block=16,
                bands=2, seed=7)
            out = _download_bounded(src, td)
            with rasterio.open(src) as a, rasterio.open(out) as b:
                self.assertEqual(a.width, b.width)
                self.assertEqual(a.height, b.height)
                self.assertEqual(a.count, b.count)
                np.testing.assert_array_equal(a.read(), b.read())
                self.assertEqual(list(a.descriptions), list(b.descriptions))

    def test_peak_memory_bounded_for_large_sparse(self):
        with tempfile.TemporaryDirectory() as td:
            src, logical = _write_sparse_large_geotiff(
                str(Path(td) / "big.tif"))
            tracemalloc.start()
            try:
                out = _download_bounded(src, td)
                _, peak = tracemalloc.get_traced_memory()
            finally:
                tracemalloc.stop()
            self.assertTrue(Path(out).is_file())
            # Whole-band load would allocate ~logical bytes; windowed
            # copy must stay far below that.
            self.assertLess(
                peak, 32 * 1024 * 1024,
                f"peak {peak} bytes for logical {logical} px")


class IngestPutFileMemoryTest(unittest.TestCase):
    def _ingest_env(self, td: str, dataset_id: str = "mem-ds"):
        root = Path(td)
        ds_dir = root / "datasets"
        arc_root = root / "archive"
        _write_card(ds_dir, dataset_id)
        store = LocalStore(root / "store")
        svc = RasterService(mock.MagicMock(), actor="test", store=store,
                            datasets_dir=ds_dir, archive_root=arc_root)
        return svc, store, dataset_id

    def test_ingest_streams_via_put_file(self):
        with tempfile.TemporaryDirectory() as td:
            src = _write_tiled_geotiff(str(Path(td) / "asset.tif"))
            svc, store, dataset_id = self._ingest_env(td)
            registered = {}

            def _reg(**kw):
                registered.update(kw)
                return {"asset_id": "aid", "asset_key": kw["asset_key"],
                        "version": kw["version"], "status": "validated",
                        "locator": kw["locator"], "sha256": kw["sha256"]}

            svc._register_asset = _reg  # type: ignore[method-assign]
            with mock.patch.object(store, "put",
                                   side_effect=AssertionError(
                                       "ingest must not use store.put")):
                res = svc.ingest(
                    src, dataset_id=dataset_id, asset_key="k/stream",
                    convert_cog=False)
            self.assertEqual(res["status"], "validated")
            digest, size = sha256_file(src)
            self.assertEqual(registered["sha256"], digest)
            self.assertEqual(registered["size_bytes"], size)
            self.assertEqual(store.head(registered["locator"])["sha256"],
                             digest)
            self.assertIn("source_snapshot",
                          registered["metadata"]["source"])

    def test_ingest_peak_memory_for_large_sparse(self):
        with tempfile.TemporaryDirectory() as td:
            src, logical = _write_sparse_large_geotiff(
                str(Path(td) / "big.tif"))
            svc, store, dataset_id = self._ingest_env(td)
            svc._register_asset = lambda **kw: {  # type: ignore[method-assign]
                "asset_id": "aid", "asset_key": kw["asset_key"],
                "version": kw["version"], "status": "validated",
                "locator": kw["locator"], "sha256": kw["sha256"]}
            tracemalloc.start()
            try:
                res = svc.ingest(
                    src, dataset_id=dataset_id, asset_key="k/big",
                    convert_cog=False)
                _, peak = tracemalloc.get_traced_memory()
            finally:
                tracemalloc.stop()
            self.assertEqual(res["status"], "validated")
            # put_file + metadata inspect must not buffer the whole COG.
            self.assertLess(
                peak, 64 * 1024 * 1024,
                f"peak {peak} bytes for logical {logical} px")

    def test_ingest_preflight_temp_space(self):
        with tempfile.TemporaryDirectory() as td:
            src = _write_tiled_geotiff(str(Path(td) / "asset.tif"))
            size = Path(src).stat().st_size
            svc, store, dataset_id = self._ingest_env(td)
            fake = mock.Mock(free=max(size - 1, 1), total=size, used=1)
            with mock.patch("meridian.raster.service.shutil.disk_usage",
                            return_value=fake):
                with self.assertRaises(RasterError) as ctx:
                    svc.ingest(src, dataset_id=dataset_id,
                               asset_key="k/space", convert_cog=False)
            self.assertIn("insufficient temp space", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
