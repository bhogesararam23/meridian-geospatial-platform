#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.raster.vegetation_temporal_compose import (  # noqa: E402
    compose_vegetation_temporal,
)


class VegetationTemporalComposeTest(unittest.TestCase):
    def test_compose(self):
        out = compose_vegetation_temporal(
            assets=[
                {
                    "asset_id": "a1",
                    "acquired_at": "2024-01-01T00:00:00Z",
                    "licence_domain": "public_domain",
                },
                {
                    "asset_id": "a2",
                    "acquired_at": "2024-02-01T00:00:00Z",
                    "licence_domain": "public_domain",
                },
            ],
            evidence_refs=["bench-ndvi"],
        )
        self.assertFalse(out["calibration_invented"])
        self.assertFalse(out["times_invented"])
        self.assertFalse(out["production_ready"])
        self.assertFalse(out["executed"])


if __name__ == "__main__":
    unittest.main()
