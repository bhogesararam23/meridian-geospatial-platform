#!/usr/bin/env python3
"""Offline checks for GEO-0015 Maryland Wave 2 source declarations.

No network, no database. Run from repo root:
    python -m unittest tests.test_maryland_wave2_geo0015 -v
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.acquire.engine import acquire  # noqa: E402
from meridian.acquire.policy import (  # noqa: E402
    PolicyDenied,
    check_eligibility,
    is_eligible,
    require_eligible,
)
from meridian.archive.store import ArchiveStore  # noqa: E402

GNIS_CARD = ROOT / "source-manifests" / "datasets" / "usgs-gnis.json"
NAD_CARD = ROOT / "source-manifests" / "datasets" / "usdot-nad.json"
TIGER_CARD = ROOT / "source-manifests" / "datasets" / "census-tiger-line.json"
DATASETS_DIR = ROOT / "source-manifests" / "datasets"

GNIS_MD_URL = (
    "https://prd-tnm.s3.amazonaws.com/StagedProducts/GeographicNames/"
    "DomesticNames/DomesticNames_MD_Text.zip"
)
MARYLAND_SOURCE_CARDS = (
    ("usgs-gnis", GNIS_CARD),
    ("census-tiger-line", TIGER_CARD),
    ("usdot-nad", NAD_CARD),
)


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


class MarylandWave2Declarations(unittest.TestCase):
    def test_gnis_card_declares_maryland_download_url(self):
        rec = _load(GNIS_CARD)
        urls = [item["url"] for item in rec["access"]["download_urls"]]
        self.assertIn(GNIS_MD_URL, urls)
        md = next(item for item in rec["access"]["download_urls"] if item["url"] == GNIS_MD_URL)
        self.assertEqual(md["format"], "pipe-delimited text (zip)")
        self.assertIn("Maryland", md.get("notes", ""))

    def test_gnis_eligibility_fields_remain_honest(self):
        rec = _load(GNIS_CARD)
        self.assertEqual(rec["admission_status"], "candidate")
        self.assertEqual(rec["evaluation_status"], "under_evaluation")
        self.assertEqual(rec["licence"]["verification"]["status"], "unverified")

    def test_nad_remains_unadmitted(self):
        rec = _load(NAD_CARD)
        self.assertEqual(rec["admission_status"], "candidate")
        self.assertEqual(rec["evaluation_status"], "under_evaluation")
        self.assertEqual(rec["licence"]["verification"]["status"], "unverified")

    def test_tiger_eligibility_fields_remain_honest(self):
        rec = _load(TIGER_CARD)
        self.assertEqual(rec["admission_status"], "candidate")
        self.assertEqual(rec["evaluation_status"], "under_evaluation")
        self.assertEqual(rec["licence"]["verification"]["status"], "unverified")


class MarylandWave2IngestRefused(unittest.TestCase):
    """Maryland Wave 2 sources must fail closed while cards stay ineligible."""

    def test_maryland_source_cards_are_not_acquisition_eligible(self):
        for dataset_id, path in MARYLAND_SOURCE_CARDS:
            card = _load(path)
            self.assertEqual(card["dataset_id"], dataset_id)
            self.assertFalse(is_eligible(card), dataset_id)
            reasons = " ".join(check_eligibility(card))
            self.assertIn("admission_status='candidate'", reasons)
            self.assertIn("licence verification status='unverified'", reasons)
            with self.assertRaises(PolicyDenied) as cm:
                require_eligible(card)
            self.assertEqual(cm.exception.dataset_id, dataset_id)

    def test_acquire_refuses_maryland_sources_before_any_download(self):
        calls = []

        def opener(url, timeout):
            calls.append(url)
            raise AssertionError(f"download attempted for ineligible dataset: {url}")

        with tempfile.TemporaryDirectory() as tmp:
            store = ArchiveStore(Path(tmp) / "arc")
            for dataset_id, _path in MARYLAND_SOURCE_CARDS:
                with self.assertRaises(PolicyDenied) as cm:
                    acquire(
                        dataset_id,
                        store,
                        datasets_dir=DATASETS_DIR,
                        opener=opener,
                    )
                self.assertEqual(cm.exception.dataset_id, dataset_id)
                self.assertTrue(cm.exception.reasons)
        self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main()
