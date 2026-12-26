"""TileJSON must advertise real MVT layer ids, not a synthetic fallback."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.tile.server import _discover_archive_layers, _vector_layers  # noqa: E402


class TileJsonLayerDiscoveryTest(unittest.TestCase):
    def test_manifest_layers_win(self):
        layers = _vector_layers({"layers": ["boundary", "country"]})
        self.assertEqual([x["id"] for x in layers], ["boundary", "country"])

    def test_empty_manifest_discovers_sample_pmtiles_layers(self):
        src = ROOT / "renderer" / "fixtures" / "sample.pmtiles"
        locator = "file:///" + str(src).replace("\\", "/")
        discovered = _discover_archive_layers(locator)
        self.assertTrue(discovered, discovered)
        served = _vector_layers({"layers": []}, locator)
        self.assertEqual([x["id"] for x in served], discovered)
        self.assertNotEqual(discovered, ["feature"])

    def test_undecodable_archive_keeps_legacy_fallback(self):
        served = _vector_layers({"layers": []}, "file:///does-not-exist.pmtiles")
        self.assertEqual([x["id"] for x in served], ["feature"])


if __name__ == "__main__":
    unittest.main()
