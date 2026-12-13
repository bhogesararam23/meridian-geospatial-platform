"""COG scale/offset/nodata helpers (no GDAL required for pure math)."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.raster.cog import apply_scale_offset  # noqa: E402


class CogScaleOffsetTest(unittest.TestCase):
    def test_scale_offset(self):
        import numpy as np
        data = np.array([[0, 10], [20, 255]], dtype=np.float64)
        out = apply_scale_offset(data, scale=0.1, offset=1.0, nodata=255)
        self.assertAlmostEqual(out[0, 0], 1.0)
        self.assertAlmostEqual(out[0, 1], 2.0)
        self.assertTrue(np.isnan(out[1, 1]))

    def test_default_identity(self):
        import numpy as np
        data = np.array([1.0, 2.0, 3.0])
        out = apply_scale_offset(data)
        self.assertTrue(np.allclose(out, data))


if __name__ == "__main__":
    unittest.main()
