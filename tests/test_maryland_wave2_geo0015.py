#!/usr/bin/env python3
"""Offline checks for GEO-0015 Maryland Wave 2 source declarations.

No network, no database. Run from repo root:
    python -m unittest tests.test_maryland_wave2_geo0015 -v
"""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GNIS_CARD = ROOT / "source-manifests" / "datasets" / "usgs-gnis.json"
NAD_CARD = ROOT / "source-manifests" / "datasets" / "usdot-nad.json"
TIGER_CARD = ROOT / "source-manifests" / "datasets" / "census-tiger-line.json"

GNIS_MD_URL = (
    "https://prd-tnm.s3.amazonaws.com/StagedProducts/GeographicNames/"
    "DomesticNames/DomesticNames_MD_Text.zip"
)


class MarylandWave2Declarations(unittest.TestCase):
    def test_gnis_card_declares_maryland_download_url(self):
        rec = json.loads(GNIS_CARD.read_text(encoding="utf-8"))
        urls = [item["url"] for item in rec["access"]["download_urls"]]
        self.assertIn(GNIS_MD_URL, urls)
        md = next(item for item in rec["access"]["download_urls"] if item["url"] == GNIS_MD_URL)
        self.assertEqual(md["format"], "pipe-delimited text (zip)")
        self.assertIn("Maryland", md.get("notes", ""))

    def test_gnis_eligibility_fields_remain_honest(self):
        rec = json.loads(GNIS_CARD.read_text(encoding="utf-8"))
        self.assertEqual(rec["admission_status"], "candidate")
        self.assertEqual(rec["evaluation_status"], "under_evaluation")
        self.assertEqual(rec["licence"]["verification"]["status"], "unverified")

    def test_nad_remains_unadmitted(self):
        rec = json.loads(NAD_CARD.read_text(encoding="utf-8"))
        self.assertEqual(rec["admission_status"], "candidate")
        self.assertEqual(rec["evaluation_status"], "under_evaluation")
        self.assertEqual(rec["licence"]["verification"]["status"], "unverified")

    def test_tiger_eligibility_fields_remain_honest(self):
        rec = json.loads(TIGER_CARD.read_text(encoding="utf-8"))
        self.assertEqual(rec["admission_status"], "candidate")
        self.assertEqual(rec["evaluation_status"], "under_evaluation")
        self.assertEqual(rec["licence"]["verification"]["status"], "unverified")


if __name__ == "__main__":
    unittest.main()
