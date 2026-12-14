"""Pytest hooks for the Meridian test suite."""
from __future__ import annotations

import os

import pytest


@pytest.fixture(scope="session", autouse=True)
def pg_schema():
    """Apply migrations to the scratch DB once per session when PostGIS is up."""
    from tests.db_util import migrate_scratch_schema

    migrate_scratch_schema()
    yield


def pytest_collection_modifyitems(config, items):
    """Tag DB-backed tests for CI junit assertions."""
    for item in items:
        cls = getattr(item, "cls", None)
        if cls is not None and getattr(cls, "__meridian_requires_pg__", False):
            item.add_marker(pytest.mark.meridian_db)


# CI may enforce a minimum count of executed DB-backed tests via junit XML.
MERIDIAN_DB_TEST_MODULES = frozenset({
    "test_canonical_db",
    "test_coverage_cells",
    "test_coverage_grid",
    "test_e2e_db",
    "test_freshness",
    "test_freshness_snapshots",
    "test_gateway",
    "test_geonames_bulk",
    "test_match_db",
    "test_match_eval",
    "test_metrics",
    "test_migrate_lock",
    "test_pipeline_e2e",
    "test_proposals_db",
    "test_python_sdk",
    "test_raster",
    "test_raster_indices",
    "test_ratelimit_reserve",
    "test_region_pkg",
    "test_region_registry",
    "test_release_compact",
    "test_release_db",
    "test_review_regressions_db",
    "test_routing_db",
    "test_routing_package",
    "test_routing_serve_path",
    "test_search_db",
    "test_search_regions",
    "test_search_server",
    "test_tile_jobs_db",
    "test_tile_server",
    "test_unit_admission",
    "test_unit_admission_pipeline",
    "test_workflow_cancel",
    "test_workflow_db",
})