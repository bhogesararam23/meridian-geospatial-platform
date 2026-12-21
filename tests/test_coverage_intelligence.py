"""Tests for multi-dimensional coverage intelligence and public dataset transparency (GEO-0015 / Workstreams G & L)."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.coverage import COVERAGE_STATES, classify_coverage_dimensions  # noqa: E402
from meridian.gateway.catalogue import list_datasets  # noqa: E402


class _FakeCursor:
    def __init__(self, rows):
        self._rows = rows

    def fetchall(self):
        return self._rows

    def fetchone(self):
        return self._rows[0] if self._rows else (0,)


class _FakeCatalogueConn:
    def __init__(self, dataset_rows):
        self._dataset_rows = dataset_rows

    def execute(self, sql, params=()):
        if "FROM datasets" in sql:
            return _FakeCursor(self._dataset_rows)
        if "FROM dataset_releases" in sql:
            return _FakeCursor([(2,)])
        return _FakeCursor([])


class CoverageIntelligenceTest(unittest.TestCase):
    def test_distinguishes_all_six_coverage_states(self):
        self.assertEqual(
            set(COVERAGE_STATES),
            {"exists", "published", "api_available", "verified", "incomplete", "unavailable"},
        )
        # Staged-only search -> 'exists', NOT 'api_available'
        rep = classify_coverage_dimensions(
            staged_only_count=500,
            admin_entity_count=12,
            vector_tilesets=[{"tile_count": 40}],
            routing={"edge_count": 1000},
            published_dataset_count=2,
            independently_verified_datasets=2,
        )
        d = rep["dimensions"]
        self.assertEqual(d["search"]["state"], "exists")
        self.assertEqual(d["administrative"]["state"], "published")
        self.assertEqual(d["vector_tiles"]["state"], "api_available")
        self.assertEqual(d["roads_and_routing"]["state"], "incomplete")
        self.assertEqual(d["streets_and_addresses"]["state"], "unavailable")
        self.assertEqual(d["provenance"]["state"], "verified")
        self.assertTrue(rep["known_gaps"])

    def test_empty_stack_reports_unavailable_honestly(self):
        rep = classify_coverage_dimensions()
        for dim in ("administrative", "search", "streets_and_addresses",
                    "roads_and_routing", "vector_tiles", "raster", "provenance"):
            self.assertEqual(rep["dimensions"][dim]["state"], "unavailable", dim)


class PublicTransparencyCatalogueTest(unittest.TestCase):
    def test_list_datasets_exposes_transparency_without_quarantined_or_internals(self):
        pdok = json.loads(
            (ROOT / "source-manifests/datasets/pdok-bestuurlijke-gebieden.json")
            .read_text(encoding="utf-8")
        )
        quar = json.loads(
            (ROOT / "source-manifests/datasets/ibge-malhas-territoriais.json")
            .read_text(encoding="utf-8")
        )
        conn = _FakeCatalogueConn([
            ("pdok-bestuurlijke-gebieden", "kadaster", pdok),
            ("ibge-malhas-territoriais", "ibge", quar),
        ])
        out = list_datasets(conn)
        self.assertEqual(len(out), 1)
        ds = out[0]
        self.assertEqual(ds["dataset_id"], "pdok-bestuurlijke-gebieden")
        self.assertEqual(ds["licence"]["spdx_id"], "CC-BY-4.0")
        self.assertTrue(ds["redistributable"])
        self.assertTrue(ds["independently_verified"])
        self.assertTrue(ds["known_limitations"])
        self.assertEqual(ds["version"], "2026-01-28")
        self.assertNotIn("locator", ds)


if __name__ == "__main__":
    unittest.main()
