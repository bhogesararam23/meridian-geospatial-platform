#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.developer.public_catalogue import (  # noqa: E402
    catalogue_document,
    filter_public_cards,
)


class DeveloperPublicCatalogueTest(unittest.TestCase):
    def test_filters_evaluation_and_unknown(self):
        cards = [
            {"dataset_id": "tiger", "admission_status": "admitted_pilot",
             "product_publishable": True, "title": "TIGER"},
            {"dataset_id": "osm", "admission_status": "admitted",
             "evaluation_only": True},
            {"dataset_id": "mystery", "admission_status": "not_admitted"},
            {"dataset_id": "nolabel"},
        ]
        out = filter_public_cards(cards)
        ids = [d["dataset_id"] for d in out["datasets"]]
        self.assertEqual(ids, ["tiger"])
        self.assertTrue(out["datasets"][0]["product_publishable"])
        with_eval = filter_public_cards(cards, include_evaluation_only=True)
        ids2 = [d["dataset_id"] for d in with_eval["datasets"]]
        self.assertIn("osm", ids2)
        osm = next(d for d in with_eval["datasets"] if d["dataset_id"] == "osm")
        self.assertFalse(osm["product_publishable"])
        doc = catalogue_document(cards, api_base="https://maps.example")
        self.assertEqual(doc["dataset_count"], 1)


if __name__ == "__main__":
    unittest.main()
