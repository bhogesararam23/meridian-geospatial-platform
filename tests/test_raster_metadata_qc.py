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


if __name__ == "__main__":
    unittest.main()
