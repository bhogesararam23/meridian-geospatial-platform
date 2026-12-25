"""GEO-0011 M9-I: spectral indices from band COGs (synthetic exact values)."""
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import rasterio  # noqa: E402
from rasterio.transform import from_origin  # noqa: E402

from meridian.raster import indices as ix  # noqa: E402

# UTM 32N around Zürich-ish; 10 m pixels. 64x48 px.
X0, Y0, RES, W, H = 500000.0, 5250000.0, 10.0, 64, 48
BOUNDS = {"west": 8.88, "south": 47.40, "east": 9.0, "north": 47.5}


def write(path, arr, res=RES, dtype="uint16", nodata=0):
    h, w = arr.shape
    with rasterio.open(path, "w", driver="GTiff", width=w, height=h, count=1,
                       dtype=dtype, crs="EPSG:32632", nodata=nodata,
                       transform=from_origin(X0, Y0, res, res)) as d:
        d.write(arr.astype(dtype), 1)


def lonlat_bounds_of_tile():
    from rasterio.warp import transform_bounds
    return dict(zip(("west", "south", "east", "north"),
                    transform_bounds("EPSG:32632", "EPSG:4326", X0, Y0 - H * RES, X0 + W * RES, Y0), strict=False))


class IndexTest(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.d = Path(self.t.name)
        self.bounds = lonlat_bounds_of_tile()
        # DN with offset -1000: reflectance = (dn-1000)/10000
        self.red = np.full((H, W), 1500, "uint16")     # 0.05
        self.nir = np.full((H, W), 5000, "uint16")     # 0.40
        write(self.d / "red.tif", self.red)
        write(self.d / "nir.tif", self.nir)
        self.bands = {"red": {"path": str(self.d / "red.tif"), "scale": 1e-4, "offset": -0.1, "nodata": 0},
                      "nir": {"path": str(self.d / "nir.tif"), "scale": 1e-4, "offset": -0.1, "nodata": 0},
                      "green": {"path": str(self.d / "nir.tif"), "scale": 1e-4, "offset": -0.1, "nodata": 0}}

    def run_idx(self, name="ndvi", **kw):
        out = str(self.d / "o.tif")
        info = ix.compute_index_cog(name, self.bands, kw.pop("bounds", self.bounds), out, **kw)
        with rasterio.open(out) as r:
            return info, r.read(1), r

    def test_ndvi_exact_with_scale_and_offset(self):
        info, arr, r = self.run_idx()
        want = (0.40 - 0.05) / (0.40 + 0.05)           # 0.7777…
        self.assertTrue(np.allclose(arr[arr != ix.NODATA], want, atol=1e-6))
        self.assertAlmostEqual(info["stats"]["mean"], want, places=5)
        self.assertEqual(r.nodata, ix.NODATA)
        self.assertEqual(info["valid_fraction"], 1.0)

    def test_ignoring_the_offset_would_give_a_different_answer(self):
        raw = (5000 - 1500) / (5000 + 1500)            # 0.538 — what a no-offset NDVI gives
        info, arr, _ = self.run_idx()
        self.assertGreater(abs(float(arr[arr != ix.NODATA].mean()) - raw), 0.2)

    def test_nodata_and_nonpositive_sum_are_masked_and_counted(self):
        red = self.red.copy()
        nir = self.nir.copy()
        red[0, :4] = 0                                  # nodata
        red[1, :3] = 1000
        nir[1, :3] = 1000            # reflectance 0 + 0 → sum 0
        write(self.d / "red.tif", red)
        write(self.d / "nir.tif", nir)
        info, arr, _ = self.run_idx()
        self.assertEqual(int((arr == ix.NODATA).sum()), 4 + 3)
        self.assertEqual(info["masked"]["negative_reflectance_or_zero_sum"], 3)
        self.assertEqual(info["masked"]["nodata_or_other"], 4)

    def test_negative_reflectance_never_explodes_the_ratio(self):
        # REAL DEFECT (Sentinel-2 L2A, DN below the -0.1 offset): red DN 1 ->
        # reflectance -0.0999, NIR DN 2500 -> 0.15; a+b = 0.0501 > 0 passed the
        # old "sum > 0" guard and produced NDVI = 5.0 (max 1927 on the scene).
        red = self.red.copy()
        nir = self.nir.copy()
        red[0, 0] = 1
        nir[0, 0] = 2500
        write(self.d / "red.tif", red)
        write(self.d / "nir.tif", nir)
        info, arr, _ = self.run_idx()
        self.assertEqual(arr[0, 0], ix.NODATA)
        self.assertEqual(info["masked"]["negative_reflectance_or_zero_sum"], 1)

    def test_valid_output_is_always_within_unit_range_on_noisy_data(self):
        rng = np.random.default_rng(11)
        write(self.d / "red.tif", rng.integers(1, 12000, (H, W)))      # includes DN < offset
        write(self.d / "nir.tif", rng.integers(1, 12000, (H, W)))
        info, arr, _ = self.run_idx(max_negative_fraction=1.0)   # ~8% DN<1000 is expected here
        v = arr[arr != ix.NODATA]
        self.assertGreater(v.size, 0)
        self.assertGreaterEqual(float(v.min()), -1.0)
        self.assertLessEqual(float(v.max()), 1.0)
        self.assertGreaterEqual(info["stats"]["min"], -1.0)
        self.assertLessEqual(info["stats"]["max"], 1.0)

    def test_declared_offset_contradicted_by_pixels_fails_closed(self):
        # REAL CASE: pixels without the +1000 offset (veg red DN ~420, NIR ~2900)
        # described by metadata that claims offset -0.1 => most pixels negative.
        write(self.d / "red.tif", np.full((H, W), 420, "uint16"))
        write(self.d / "nir.tif", np.full((H, W), 2900, "uint16"))
        out = self.d / "o.tif"
        with self.assertRaises(ix.OffsetInconsistent) as cm:
            ix.compute_index_cog("ndvi", self.bands, self.bounds, str(out))
        self.assertIn("declared offset contradicts", str(cm.exception))
        self.assertFalse(out.exists(), "no misleading raster may be left behind")
        # the same pixels with the evidence-based offset (0) are plausible
        for k in ("red", "nir"):
            self.bands[k]["offset"] = 0.0
        info, arr, _ = self.run_idx()
        self.assertTrue(np.allclose(arr, (2900 - 420) / (2900 + 420), atol=1e-6))
        self.assertEqual(info["negative_fraction_of_usable"], 0.0)

    def test_scl_masks_cloud_and_is_upsampled_nearest(self):
        scl = np.full((H // 2, W // 2), 4, "uint8")
        scl[0, 0] = 9                                   # one 20 m cloud pixel = 2x2 at 10 m
        scl[5, 5] = 11                                  # snow
        write(self.d / "scl.tif", scl, res=20.0, dtype="uint8", nodata=0)
        info, arr, _ = self.run_idx(scl={"path": str(self.d / "scl.tif")})
        self.assertEqual(int((arr == ix.NODATA).sum()), 8)
        self.assertEqual(info["masked"]["scl_unusable"], 8)
        self.assertTrue((arr[0:2, 0:2] == ix.NODATA).all())

    def test_scl_layer_with_mismatched_crs_is_refused(self):
        # review #195 / I2-1: the SCL window is computed in the SCL dataset's
        # own CRS — a different CRS would silently mis-sample.
        scl = np.full((H // 2, W // 2), 4, "uint8")
        scl_path = self.d / "scl4326.tif"
        with rasterio.open(scl_path, "w", driver="GTiff", width=W // 2,
                           height=H // 2, count=1, dtype="uint8",
                           crs="EPSG:4326", nodata=0,
                           transform=from_origin(8.0, 47.6, 0.001, 0.001)) as d:
            d.write(scl, 1)
        out = self.d / "o.tif"
        with self.assertRaises(ValueError) as cm:
            ix.compute_index_cog("ndvi", self.bands, self.bounds, str(out),
                                 scl={"path": str(scl_path)})
        self.assertIn("SCL layer CRS", str(cm.exception))
        self.assertFalse(out.exists())

    def test_block_size_does_not_change_the_result(self):
        rng = np.random.default_rng(3)
        write(self.d / "red.tif", rng.integers(1100, 4000, (H, W)))
        write(self.d / "nir.tif", rng.integers(1100, 9000, (H, W)))
        _, a, _ = self.run_idx(block=8)
        _, b, _ = self.run_idx(block=4096)
        self.assertTrue(np.array_equal(a, b))

    def test_window_is_subset_and_georeferenced(self):
        b = self.bounds
        half = {"west": b["west"], "south": b["south"],
                "east": (b["west"] + b["east"]) / 2, "north": b["north"]}
        info, arr, r = self.run_idx(bounds=half)
        self.assertLess(info["width"], W)
        self.assertGreaterEqual(info["width"], W // 2 - 2)
        self.assertEqual(str(r.crs), "EPSG:32632")
        self.assertAlmostEqual(r.transform.c, X0, delta=RES)

    def test_ndwi_water_positive_vegetation_negative(self):
        write(self.d / "green.tif", np.full((H, W), 3000, "uint16"))   # 0.20
        self.bands["green"]["path"] = str(self.d / "green.tif")
        _, arr, _ = self.run_idx("ndwi")
        self.assertTrue(np.allclose(arr, (0.20 - 0.40) / (0.20 + 0.40), atol=1e-6))

    def test_nbr_registered_as_normalised_difference(self):
        """NBR uses the same (NIR-SWIR)/(NIR+SWIR) family as NDVI/NDWI."""
        self.assertEqual(ix.INDICES["nbr"], ("nir", "swir"))
        write(self.d / "swir.tif", np.full((H, W), 2000, "uint16"))  # 0.10
        self.bands["swir"] = {
            **self.bands["nir"],
            "path": str(self.d / "swir.tif"),
        }
        _, arr, _ = self.run_idx("nbr")
        # NIR 0.40, SWIR 0.10 → (0.3)/(0.5) = 0.6
        self.assertTrue(np.allclose(arr, 0.6, atol=1e-6))

    def test_errors(self):
        with self.assertRaises(ValueError):
            self.run_idx("evi")
        with self.assertRaises(ValueError):
            self.run_idx(bounds={"west": 0, "south": 0, "east": 1, "north": 1})   # no overlap
        with self.assertRaises(ValueError):
            self.run_idx(bounds={"west": 9, "south": 47, "east": 8, "north": 48})  # empty
        write(self.d / "nir.tif", np.full((H, W - 1), 5000, "uint16"))
        with self.assertRaises(ValueError):
            self.run_idx()                                # different grids


if __name__ == "__main__":
    unittest.main()


# ---------------------------------------------------------------- pipeline stage
from db_util import requires_pg  # noqa: E402


class _Ctx:
    def __init__(self, conn, inp):
        self.conn, self.input, self.workflow_id = conn, inp, "wf-test"


@requires_pg
class IndexStageTest(unittest.TestCase):
    def setUp(self):
        from meridian.db import connect
        from db_util import truncate_canonical
        from meridian.storage import LocalStore
        self.conn = connect()
        truncate_canonical(self.conn)
        self.conn.commit()
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        d = Path(self.t.name)
        write(d / "red.tif", np.full((H, W), 1500, "uint16"))
        write(d / "nir.tif", np.full((H, W), 5000, "uint16"))
        self.store = LocalStore(d / "store")
        self.inp = {
            "dataset_id": "sentinel-2-cogs", "index": "ndvi", "bounds": lonlat_bounds_of_tile(),
            "bands": {"red": {"path": str(d / "red.tif"), "scale": 1e-4, "offset": -0.1, "nodata": 0},
                      "nir": {"path": str(d / "nir.tif"), "scale": 1e-4, "offset": -0.1, "nodata": 0}},
            "scene": {"id": "SYNTH_A", "processing_baseline": "05.13"}}

    def tearDown(self):
        self.conn.close()

    def test_stage_output_ingests_as_a_validated_cog_with_provenance(self):
        import os
        from meridian.raster import jobs
        from meridian.raster.service import RasterService
        out = jobs.index_compute(_Ctx(self.conn, self.inp))
        try:
            self.assertTrue(os.path.basename(out["source"]).startswith("meridian-index-"))
            q = out["index_result"]
            self.assertAlmostEqual(q["stats"]["mean"], 0.35 / 0.45, places=5)
            res = RasterService(
                self.conn, actor="t", store=self.store,
                archive_root=str(Path(self.t.name) / "archive"),
            ).ingest(
                out["source"], dataset_id="sentinel-2-cogs",
                asset_key="idx/ndvi/synth/v1",
                licence_domains=["open"],
                attribution="Contains modified Copernicus Sentinel data",
                extra_meta=out["extra_meta"])
            self.assertEqual(res["status"], "validated")
            a = RasterService(self.conn, actor="t", store=self.store).get_asset(res["asset_id"])
            self.assertEqual(len(a["metadata"]["source"]["source_snapshot"]["sha256"]), 64)
            d = a["metadata"]["derivative"]
            self.assertEqual(d["kind"], "ndvi")
            self.assertEqual(d["scene"]["id"], "SYNTH_A")
            self.assertEqual(d["inputs"]["red"]["offset"], -0.1)
            self.assertEqual(a["licence_domains"], ["open"])
        finally:
            os.path.exists(out["source"]) and os.unlink(out["source"])

    def test_ineligible_dataset_is_refused_before_any_compute(self):
        from meridian.raster import jobs
        from meridian.workflow.errors import PermanentError
        self.inp["dataset_id"] = "osm-planet"            # quarantined / osm domain
        with self.assertRaises(PermanentError) as cm:
            jobs.index_compute(_Ctx(self.conn, self.inp))
        self.assertIn("not eligible", str(cm.exception))

    def test_inconsistent_offset_is_a_permanent_stage_failure_and_leaves_no_temp_file(self):
        import glob
        import tempfile as tf
        from meridian.raster import jobs
        from meridian.workflow.errors import PermanentError
        d = Path(self.t.name)
        write(d / "red.tif", np.full((H, W), 420, "uint16"))
        write(d / "nir.tif", np.full((H, W), 2900, "uint16"))
        before = set(glob.glob(f"{tf.gettempdir()}/meridian-index-*"))
        with self.assertRaises(PermanentError) as cm:
            jobs.index_compute(_Ctx(self.conn, self.inp))
        self.assertIn("declared offset contradicts", str(cm.exception))
        self.assertEqual(set(glob.glob(f"{tf.gettempdir()}/meridian-index-*")), before)


class NdviColormapTest(unittest.TestCase):
    def test_fixed_range_same_value_same_colour_in_any_tile(self):
        from meridian.raster.server import _apply_colormap
        a = np.array([[0.8, 0.8], [0.1, -9999.0]], "float64")
        b = np.array([[0.8, -0.5], [0.99, 0.2]], "float64")   # different tile statistics
        ca = _apply_colormap(a, "ndvi", -9999.0)
        cb = _apply_colormap(b, "ndvi", -9999.0)
        self.assertTrue((ca[0, 0] == cb[0, 0]).all(), "0.8 must map identically across tiles")
        self.assertEqual(int(ca[1, 1, 3]), 0, "nodata is transparent")
        # greener for denser vegetation
        lo = _apply_colormap(np.array([[0.1]]), "ndvi", None)[0, 0]
        hi = _apply_colormap(np.array([[0.85]]), "ndvi", None)[0, 0]
        self.assertGreater(int(lo[0]), int(hi[0]))            # less red when dense
        self.assertGreater(int(hi[1]), int(hi[0]))            # green dominant

    def test_ndvi_is_a_registered_colormap(self):
        from meridian.raster.model import KNOWN_COLORMAPS
        self.assertIn("ndvi", KNOWN_COLORMAPS)


@requires_pg
class RasterWorkflowChainingTest(unittest.TestCase):
    """REGRESSION (found while publishing the first real NDVI): the raster
    pipelines' later stages read the PREVIOUS stage's output from ctx.input,
    but the engine only passes the workflow input (prior outputs arrive via
    ctx.prior_outputs). raster_register/raster_activate therefore never saw
    asset_id, and raster_ingest never saw the derivative `source` — the raster
    workflows had only ever been unit-tested stage by stage."""

    def setUp(self):
        import os
        from meridian.db import connect
        from db_util import truncate_canonical
        self.conn = connect()
        truncate_canonical(self.conn)
        self.conn.commit()
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.d = Path(self.t.name)
        self._old = os.environ.get("MERIDIAN_STORE")
        os.environ["MERIDIAN_STORE"] = f"local://{self.d}/store"
        self.addCleanup(lambda: os.environ.pop("MERIDIAN_STORE", None) if self._old is None
                        else os.environ.__setitem__("MERIDIAN_STORE", self._old))
        write(self.d / "red.tif", np.full((H, W), 1500, "uint16"))
        write(self.d / "nir.tif", np.full((H, W), 5000, "uint16"))

    def tearDown(self):
        self.conn.close()

    def _run(self, kind, inp, key):
        from meridian.pipeline import build_engine
        from meridian.workflow.worker import Worker
        eng = build_engine(self.conn)
        sub = eng.submit(kind, inp, key)
        self.conn.commit()
        Worker(eng, worker_id="w", lease_ttl=120).run_loop()
        self.conn.commit()
        return self.conn.execute("SELECT status, error FROM workflows WHERE workflow_id=%s",
                                 (sub["workflow_id"],)).fetchone()

    def test_raster_ingest_workflow_runs_end_to_end(self):
        import json
        ds = self.d / "datasets"
        ds.mkdir()
        card = {
            "schema_version": "1.0", "dataset_id": "t-ds",
            "provider_id": "test-prov", "title": "T", "category": "other",
            "coverage": {"type": "global"},
            "access": {
                "landing_page": "https://example.com/ds",
                "download_urls": [{"url": "https://example.com/a.tif",
                                   "format": "tif", "access": "direct"}],
                "formats": ["tif"], "access_mechanism": "direct_download",
                "auth_required": "none", "availability": "available",
            },
            "licence": {
                "name": "CC0", "spdx_id": "CC0-1.0",
                "licence_url": "https://creativecommons.org/publicdomain/zero/1.0/",
                "scope": "dataset", "attribution": "t",
                "permissions": {"redistribution": "yes", "modification": "yes",
                                "commercial_use": "yes", "share_alike": "no"},
                "database_rights": "none_identified", "restrictions": [],
                "verification": {"status": "verified", "method": "t",
                                 "evaluated_at": "2026-12-02"},
            },
            "licence_domain": "open", "evaluation_status": "verified",
            "admission_status": "accepted",
            "evidence": [{"url": "https://example.com/lic",
                          "supports": ["licence"], "checked_at": "2026-12-02",
                          "result": "ok"}],
        }
        (ds / "t-ds.json").write_text(json.dumps(card), encoding="utf-8")
        st, err = self._run("raster_ingest", {
            "source": str(self.d / "nir.tif"), "dataset_id": "t-ds",
            "asset_key": "t/a/v1", "licence_domains": ["open"],
            "tileset_key": "t-a-tiles",
            "tileset_config": {"bands": [1], "format": "png",
                               "colormap": "gray"},
            "datasets_dir": str(ds),
            "archive_root": str(self.d / "archive")}, "rw-ingest-1")
        self.assertEqual(st, "completed", err)
        n = self.conn.execute("SELECT count(*) FROM raster_tilesets WHERE tileset_key='t-a-tiles'"
                              " AND status='active'").fetchone()[0]
        self.assertEqual(n, 1)

    def test_raster_index_workflow_publishes_an_active_ndvi_tileset(self):
        st, err = self._run("raster_index", {
            "dataset_id": "sentinel-2-cogs", "index": "ndvi",
            "bounds": lonlat_bounds_of_tile(),
            "bands": {"red": {"path": str(self.d / "red.tif"), "scale": 1e-4,
                              "offset": -0.1, "nodata": 0},
                      "nir": {"path": str(self.d / "nir.tif"), "scale": 1e-4,
                              "offset": -0.1, "nodata": 0}},
            "scene": {"id": "SYNTH"}, "asset_key": "idx/ndvi/synth/v1",
            "licence_domains": ["open"],
            "tileset_key": "idx-ndvi-synth", "min_zoom": 8, "max_zoom": 13,
            "tileset_config": {"bands": [1], "format": "png",
                               "colormap": "ndvi"},
            "archive_root": str(self.d / "archive")}, "rw-index-1")
        self.assertEqual(st, "completed", err)
        row = self.conn.execute("SELECT a.metadata->'derivative'->>'kind', t.status FROM raster_tilesets t"
                                " JOIN raster_assets a USING (asset_id) WHERE t.tileset_key='idx-ndvi-synth'"
                                ).fetchone()
        self.assertEqual(row, ("ndvi", "active"))


class IntegerCogConversionTest(unittest.TestCase):
    def test_uint16_and_uint8_sources_convert_to_valid_cogs(self):
        # REGRESSION: predictor=3 is float-only; integer rasters could not be COG-converted at all
        from meridian.raster import cog as rcog
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            for dt, name in (("uint16", "u16"), ("uint8", "u8"), ("float32", "f32")):
                write(d / f"{name}.tif", np.random.default_rng(1).integers(1, 200, (H, W)), dtype=dt)
                rep = rcog.convert_to_cog(str(d / f"{name}.tif"), str(d / f"{name}_cog.tif"))
                self.assertTrue(rep["ok"], (dt, rep))
