#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.search.reverse_autocomplete_compose import (  # noqa: E402
    compose_reverse_autocomplete,
)


class ReverseAutocompleteComposeTest(unittest.TestCase):
    def test_compose(self):
        regions = [{
            "region_id": "r1",
            "generation_id": "g1",
            "countries": ["US"],
            "bbox": [-2.0, -2.0, 2.0, 2.0],
            "status": "active",
        }]
        out = compose_reverse_autocomplete(
            lon=0.0,
            lat=0.0,
            prefix="san",
            available_regions=regions,
        )
        self.assertFalse(out["executed"])
        self.assertFalse(out["places_invented"])
        self.assertIn("reverse", out)
        self.assertIn("autocomplete", out)


if __name__ == "__main__":
    unittest.main()
