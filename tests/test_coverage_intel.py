"""Coverage intelligence aggregation helpers."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.coverage_intel import (  # noqa: E402
    routing_directionality_gap,
    summarize_layer_rows,
)


class CoverageIntelTest(unittest.TestCase):
    def test_summarize_layers(self):
        rows = [
            {"layer": "roads", "scope": "de", "cell_count": 10,
             "entity_count": 100, "source_dataset_id": "tiger_de",
             "licence_domain": "us_gov"},
            {"layer": "roads", "scope": "de", "cell_count": 5,
             "entity_count": 20, "source_dataset_id": "tiger_de"},
            {"layer": "places", "scope": "de", "cell_count": 0,
             "entity_count": 0},
        ]
        s = summarize_layer_rows(rows)
        self.assertEqual(s["total_cell_count"], 15)
        self.assertEqual(s["total_entity_count"], 120)
        self.assertIn("places:de", s["incomplete_layers"])
        roads = [x for x in s["layers"] if x["layer"] == "roads"][0]
        self.assertTrue(roads["usable"])
        self.assertEqual(roads["cell_count"], 15)

    def test_directionality_gap_unknown(self):
        g = routing_directionality_gap({
            "total": 100, "unknown": 100, "yes": 0, "reverse": 0, "no": 0,
        })
        self.assertFalse(g["directional_routing_ready"])
        self.assertIsNotNone(g["reason"])

    def test_directionality_gap_ready(self):
        g = routing_directionality_gap({
            "total": 50, "unknown": 0, "yes": 10, "reverse": 5, "no": 35,
        })
        self.assertTrue(g["directional_routing_ready"])


if __name__ == "__main__":
    unittest.main()
