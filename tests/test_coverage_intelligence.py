"""Tests for multi-dimensional coverage intelligence and public dataset transparency (GEO-0015 / Workstreams G & L)."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.coverage import (  # noqa: E402
    ADDRESS_ENTITY_CLASSES, ADMIN_ENTITY_CLASSES, BUILDING_ENTITY_CLASSES,
    COVERAGE_STATES, classify_coverage_dimensions)
from meridian.freshness import dataset_cadence_staleness  # noqa: E402
from meridian.gateway.catalogue import (  # noqa: E402
    card_independently_verified, coverage, list_datasets)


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
                    "buildings", "roads_and_routing", "vector_tiles", "raster",
                    "provenance"):
            self.assertEqual(rep["dimensions"][dim]["state"], "unavailable", dim)

    def test_unnamed_buildings_are_published_not_searchable(self):
        published = classify_coverage_dimensions(building_count=80)
        self.assertEqual(published["dimensions"]["buildings"]["state"], "published")
        self.assertEqual(published["dimensions"]["buildings"]["entity_count"], 80)
        self.assertTrue(any("unnamed" in gap for gap in published["known_gaps"]))
        served = classify_coverage_dimensions(
            building_count=80, building_search_doc_count=80)
        self.assertEqual(
            served["dimensions"]["buildings"]["state"], "api_available")
        staged = classify_coverage_dimensions(staged_building_count=80)
        self.assertEqual(staged["dimensions"]["buildings"]["state"], "exists")

    def test_address_stays_unavailable_unless_published_count_positive(self):
        staged_only = classify_coverage_dimensions(
            staged_only_count=5000, address_count=0,
            address_search_doc_count=12)
        self.assertEqual(
            staged_only["dimensions"]["streets_and_addresses"]["state"],
            "unavailable")
        self.assertEqual(
            staged_only["dimensions"]["streets_and_addresses"]["address_count"],
            0)
        published = classify_coverage_dimensions(address_count=3)
        self.assertEqual(
            published["dimensions"]["streets_and_addresses"]["state"],
            "published")
        served = classify_coverage_dimensions(
            address_count=3, address_search_doc_count=3)
        self.assertEqual(
            served["dimensions"]["streets_and_addresses"]["state"],
            "api_available")

    def test_admin_distinguishes_exists_published_and_api_available(self):
        staged = classify_coverage_dimensions(staged_admin_count=12)
        self.assertEqual(staged["dimensions"]["administrative"]["state"], "exists")
        published = classify_coverage_dimensions(admin_entity_count=12)
        self.assertEqual(
            published["dimensions"]["administrative"]["state"], "published")
        served = classify_coverage_dimensions(
            admin_entity_count=12, admin_search_doc_count=12)
        self.assertEqual(
            served["dimensions"]["administrative"]["state"], "api_available")
        # GeoNames-style search regions can be API-available even when the
        # canonical entity_class allowlist count is still zero.
        search_only = classify_coverage_dimensions(admin_search_doc_count=4)
        self.assertEqual(
            search_only["dimensions"]["administrative"]["state"],
            "api_available")
        self.assertIn("boundary", ADMIN_ENTITY_CLASSES)
        pdok = json.loads(
            (ROOT / "source-manifests/datasets/pdok-bestuurlijke-gebieden.json")
            .read_text(encoding="utf-8"))
        self.assertEqual(pdok["licence"]["verification"]["status"], "verified")
        self.assertFalse(card_independently_verified(pdok))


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
        self.assertFalse(ds["independently_verified"])
        self.assertIn("NOT independently reviewed", " ".join(ds["known_limitations"]))
        self.assertTrue(ds["known_limitations"])
        self.assertEqual(ds["version"], "2026-01-28")
        self.assertNotIn("locator", ds)
        self.assertEqual(ds["licence"]["attribution"], pdok["licence"]["attribution"])
        self.assertEqual(ds["licence"]["verification"]["status"], "verified")
        self.assertEqual(
            ds["licence"]["verification"]["evaluated_at"],
            pdok["licence"]["verification"]["evaluated_at"])
        self.assertEqual(ds["dates"]["licence_evaluated"], "2026-12-22")
        self.assertEqual(ds["staleness"]["probe"], "not_performed")
        self.assertIn(ds["staleness"]["status"],
                      ("fresh", "aging", "stale", "unknown"))
        dumped = json.dumps(ds)
        self.assertNotIn("locator", dumped)
        self.assertNotIn("C:\\", dumped)

    def test_unadmitted_nad_is_omitted_from_public_catalogue(self):
        nad = json.loads(
            (ROOT / "source-manifests/datasets/usdot-nad.json")
            .read_text(encoding="utf-8")
        )
        self.assertEqual(nad["admission_status"], "candidate")
        conn = _FakeCatalogueConn([
            ("usdot-nad", "usdot-bts", nad),
        ])
        out = list_datasets(conn)
        self.assertEqual(out, [])


class _FakeCoverageCursor:
    def __init__(self, rows):
        self._rows = rows

    def fetchall(self):
        return self._rows

    def fetchone(self):
        return self._rows[0] if self._rows else None


class _FakeCoverageConn:
    """Minimal catalogue.coverage() connection: empty published stack."""

    def __init__(self, *, admin_entities=0, address_entities=0,
                 building_entities=0, staged=0, staged_admin=0,
                 staged_building=0, admin_docs=0, address_docs=0,
                 building_docs=0, search_rows=None, datasets=None,
                 snapshot_rows=None):
        self.admin_entities = admin_entities
        self.address_entities = address_entities
        self.building_entities = building_entities
        self.staged = staged
        self.staged_admin = staged_admin
        self.staged_building = staged_building
        self.admin_docs = admin_docs
        self.address_docs = address_docs
        self.building_docs = building_docs
        self.search_rows = list(search_rows or [])
        self.datasets = list(datasets or [])
        self.snapshot_rows = list(snapshot_rows or [])
        self.sqls: list[str] = []
        self.params: list[tuple] = []

    def execute(self, sql, params=()):
        text = " ".join(sql.split())
        self.sqls.append(text)
        self.params.append(tuple(params) if params else ())
        if "FROM tile_tilesets" in text:
            return _FakeCoverageCursor([])
        if "FROM raster_tilesets" in text:
            return _FakeCoverageCursor([])
        if "FROM routing_graph_generations" in text:
            return _FakeCoverageCursor([])
        if "FROM search_index_generations" in text and "search_documents" not in text:
            return _FakeCoverageCursor(self.search_rows)
        if "FROM snapshot_checks" in text:
            return _FakeCoverageCursor(self.snapshot_rows)
        if "FROM datasets d ORDER BY" in text or (
                "FROM datasets" in text and "source_records" not in text):
            return _FakeCoverageCursor(self.datasets)
        if "FROM dataset_releases" in text:
            return _FakeCoverageCursor([(0,)])
        if "FROM entities" in text:
            if _bound_address_classes(params):
                return _FakeCoverageCursor([(self.address_entities,)])
            if _bound_building_classes(params):
                return _FakeCoverageCursor([(self.building_entities,)])
            return _FakeCoverageCursor([(self.admin_entities,)])
        if "FROM source_records sr" in text:
            if "? 'building'" in text:
                return _FakeCoverageCursor([(self.staged_building,)])
            return _FakeCoverageCursor([(self.staged_admin,)])
        if "FROM source_records" in text:
            return _FakeCoverageCursor([(self.staged,)])
        if "FROM search_documents" in text:
            if _bound_address_classes(params):
                return _FakeCoverageCursor([(self.address_docs,)])
            if _bound_building_classes(params):
                return _FakeCoverageCursor([(self.building_docs,)])
            return _FakeCoverageCursor([(self.admin_docs,)])
        return _FakeCoverageCursor([])


def _bound_address_classes(params) -> bool:
    if not params:
        return False
    classes = params[0]
    if not isinstance(classes, (list, tuple)):
        return False
    return bool(set(classes) & set(ADDRESS_ENTITY_CLASSES))


def _bound_building_classes(params) -> bool:
    if not params:
        return False
    classes = params[0]
    if not isinstance(classes, (list, tuple)):
        return False
    return bool(set(classes) & set(BUILDING_ENTITY_CLASSES))


class MeasuredCoverageEndpointTest(unittest.TestCase):
    def test_empty_coverage_keeps_address_unavailable_and_unknown_freshness(self):
        cov = coverage(_FakeCoverageConn())
        self.assertEqual(
            cov["dimensions"]["streets_and_addresses"]["state"], "unavailable")
        self.assertEqual(
            cov["dimensions"]["administrative"]["state"], "unavailable")
        self.assertEqual(
            cov["dimensions"]["buildings"]["state"], "unavailable")
        self.assertEqual(cov["freshness"]["snapshots"]["status"], "unknown")
        self.assertEqual(cov["freshness"]["cadence"]["status"], "unknown")
        self.assertIn("probe was not performed",
                      cov["freshness"]["cadence"]["note"])

    def test_measured_admin_and_address_counts_drive_states(self):
        cov = coverage(_FakeCoverageConn(
            admin_entities=8, address_entities=0, staged_admin=8,
            admin_docs=8,
            search_rows=[("active", 20, "nl")],
        ))
        self.assertEqual(cov["search"]["scope"], "nl")
        self.assertEqual(
            cov["dimensions"]["administrative"]["state"], "api_available")
        self.assertEqual(
            cov["dimensions"]["streets_and_addresses"]["state"], "unavailable")
        self.assertEqual(
            cov["dimensions"]["streets_and_addresses"]["address_count"], 0)

    def test_measured_unnamed_buildings_stay_published(self):
        cov = coverage(_FakeCoverageConn(
            building_entities=80, staged_building=80, building_docs=0,
            search_rows=[("active", 20, "nl")],
        ))
        self.assertEqual(cov["dimensions"]["buildings"]["state"], "published")
        self.assertEqual(cov["dimensions"]["buildings"]["entity_count"], 80)
        self.assertEqual(cov["dimensions"]["buildings"]["search_doc_count"], 0)
        self.assertTrue(any(
            "unnamed" in gap for gap in cov["known_gaps"]))

    def test_admin_sql_includes_boundary_entity_class(self):
        conn = _FakeCoverageConn(admin_entities=342, admin_docs=342)
        coverage(conn)
        admin_calls = [
            (sql, params) for sql, params in zip(
                conn.sqls, conn.params, strict=True)
            if "FROM entities" in sql
            and not _bound_address_classes(params)
            and not _bound_building_classes(params)
        ]
        self.assertTrue(admin_calls)
        self.assertIn("boundary", admin_calls[0][1][0])
        search_calls = [
            (sql, params) for sql, params in zip(
                conn.sqls, conn.params, strict=True)
            if "FROM search_documents" in sql
            and not _bound_address_classes(params)
            and not _bound_building_classes(params)
        ]
        self.assertTrue(search_calls)
        self.assertIn("boundary", search_calls[0][1][0])

    def test_published_unreviewed_datasets_are_not_provenance_verified(self):
        pdok = json.loads(
            (ROOT / "source-manifests/datasets/pdok-bestuurlijke-gebieden.json")
            .read_text(encoding="utf-8"))
        cov = coverage(_FakeCoverageConn(
            datasets=[("pdok-bestuurlijke-gebieden", "kadaster", pdok)],
        ))
        self.assertEqual(cov["dimensions"]["provenance"]["state"], "incomplete")
        self.assertEqual(
            cov["dimensions"]["provenance"]["independently_verified_datasets"],
            0)

    def test_dataset_cadence_staleness_unknown_without_timestamp(self):
        report = dataset_cadence_staleness({"dates": {}, "access": {}})
        self.assertEqual(report["status"], "unknown")
        self.assertEqual(report["probe"], "not_performed")


if __name__ == "__main__":
    unittest.main()
