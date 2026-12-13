#!/usr/bin/env python3
"""Raster metadata QC — no GDAL open required."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.raster import metadata_qc as MQ  # noqa: E402


class RasterMetadataQcTest(unittest.TestCase):
    def test_band_scale_offset_ok(self):
        rep = MQ.validate_band_scale_offset([
            {"band": 1, "scale": 0.1, "offset": -10.0, "nodata": -9999},
        ])
        self.assertTrue(rep["ok"])

    def test_rejects_zero_scale(self):
        rep = MQ.validate_band_scale_offset([
            {"band": 1, "scale": 0.0, "offset": 0.0},
        ])
        self.assertFalse(rep["ok"])
        self.assertTrue(any(i["error"] == "scale_zero" for i in rep["issues"]))

    def test_inspect_doc(self):
        ok = MQ.validate_inspect_doc({
            "width": 10, "height": 20, "crs": "EPSG:4326",
            "bands": [{"band": 1, "scale": 1.0, "offset": 0.0}],
        })
        self.assertTrue(ok["ok"])
        bad = MQ.validate_inspect_doc({
            "width": 0, "height": 5, "crs": None,
            "bands": [{"band": 1, "scale": "x", "offset": 0}],
        })
        self.assertFalse(bad["ok"])

    def test_inspect_carries_bands_and_qc(self):
        import tempfile
        from pathlib import Path
        import numpy as np
        import rasterio
        from rasterio.transform import from_bounds
        from meridian.raster import cog as rcog

        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "t.tif"
            transform = from_bounds(-1, -1, 1, 1, 32, 32)
            with rasterio.open(
                p, "w", driver="GTiff", height=32, width=32, count=1,
                dtype="float32", crs="EPSG:4326", transform=transform,
                tiled=True, blockxsize=16, blockysize=16,
            ) as ds:
                ds.write(np.zeros((32, 32), dtype="float32"), 1)
            info = rcog.inspect(str(p))
            self.assertIn("band_scale_offset", info)
            self.assertEqual(info["band_scale_offset"][0]["scale"], 1.0)
            qc_doc = rcog.inspect_with_qc(str(p))
            self.assertTrue(qc_doc["metadata_qc_ok"])
            rep = rcog.validate_cog(str(p))
            names = [c["name"] for c in rep["checks"]]
            self.assertIn("metadata_qc", names)


if __name__ == "__main__":
    unittest.main()
