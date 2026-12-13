#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.raster.vegetation_catalogue import (  # noqa: E402
    gate_index_enablement,
    inventory_vegetation_indices,
)


class VegetationCatalogueTest(unittest.TestCase):
    def test_inventory_and_gate(self):
        inv = inventory_vegetation_indices()
        self.assertFalse(inv["calibration_invented"])
        self.assertTrue(inv["gdal_preferred"])
        gate = gate_index_enablement(
            "ndvi", evidence_refs=["bench/ndvi_de.json"])
        self.assertTrue(gate["allowed"])
        self.assertFalse(gate["production_ready"])
        evi = gate_index_enablement("evi", evidence_refs=["x"])
        self.assertFalse(evi["allowed"])


if __name__ == "__main__":
    unittest.main()
