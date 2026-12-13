#!/usr/bin/env python3
"""NBR registration — isolated from PostGIS-heavy index suite."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.raster import indices as ix  # noqa: E402


class NbrIndexTest(unittest.TestCase):
    def test_nbr_registered(self):
        self.assertIn("nbr", ix.INDICES)
        self.assertEqual(ix.INDICES["nbr"], ("nir", "swir"))


if __name__ == "__main__":
    unittest.main()
