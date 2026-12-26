"""GeoNames Netherlands dump URL is declared; admission stays unchanged."""
from __future__ import annotations

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CARD = ROOT / "source-manifests" / "datasets" / "geonames.json"
NL_URL = "https://download.geonames.org/export/dump/NL.zip"


class GeonamesNetherlandsUrlTest(unittest.TestCase):
    def test_nl_dump_url_is_declared(self):
        rec = json.loads(CARD.read_text(encoding="utf-8"))
        urls = [item["url"] for item in rec["access"]["download_urls"]]
        self.assertIn(NL_URL, urls)
        self.assertEqual(rec["admission_status"], "accepted")
        self.assertEqual(rec["licence"]["spdx_id"], "CC-BY-4.0")


if __name__ == "__main__":
    unittest.main()
