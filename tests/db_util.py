"""Shared DB fixture for DB-backed tests. Skips loudly (unittest
reports SKIPPED) when PostGIS is unavailable — never silently.

WARNING: tests TRUNCATE canonical tables. Always point
MERIDIAN_PG_DB at a disposable database (e.g. `meridian_test`),
never at a database holding pilot/production state."""
from __future__ import annotations

import os
import unittest


def pg_available() -> tuple[bool, str]:
    try:
        from meridian.db import connect, migrate
        conn = connect()
        migrate(conn)
        conn.commit()
        conn.close()
        return True, ""
    except Exception as exc:  # noqa: BLE001
        return False, str(exc)


_OK, _WHY = pg_available()

requires_pg = unittest.skipUnless(
    _OK, f"PostGIS not available: {_WHY}. Start: docker compose up -d "
         "(needs MERIDIAN_PG_PASSWORD env)"
)


def fresh_conn():
    from meridian.db import connect
    return connect()


def assert_scratch_db(conn) -> str:
    """Refuse destructive test operations against a non-scratch DB.

    Returns the database name. A database qualifies as scratch when
    its name contains 'test' (e.g. `meridian_test`) or when
    MERIDIAN_SCRATCH_OK=1 is set explicitly. This guard exists because
    a truncate once erased the M5 pilot state (GEO-0008 incident)."""
    import os
    name = conn.execute("SELECT current_database()").fetchone()[0]
    if "test" in name.lower() or os.environ.get("MERIDIAN_SCRATCH_OK") == "1":
        return name
    raise RuntimeError(
        f"refusing destructive test operation on database {name!r}: "
        "tests truncate canonical tables and must run against a "
        "scratch database (name containing 'test', or set "
        "MERIDIAN_SCRATCH_OK=1 to override deliberately)")


def truncate_canonical(conn) -> None:
    """Reset canonical tables between tests (keeps schema_migrations).
    Refuses to run on a non-scratch database — see assert_scratch_db."""
    assert_scratch_db(conn)
    tables = [
        "representation_assertion_links", "representations", "geometry_versions",
        "relationships", "candidate_matches", "external_identifier_mappings",
        "assertions", "observations", "entities",
        "proposal_verdicts", "policy_decisions", "proposals", "change_events",
        "quality_assessments", "provenance_links",
        "source_records", "extraction_runs",
        "assets", "dataset_releases", "datasets", "sources",
        "stage_attempts", "workflow_stages", "workflows",
        "release_activations", "release_artifacts", "releases",
        "tile_tilesets",
        "search_document_sources", "search_name_prefixes",
        "search_names", "search_documents", "search_index_generations",
        "routing_turn_restrictions", "routing_edges", "routing_nodes",
        "routing_graph_generations",
        "raster_tilesets", "raster_assets",
        "source_checks", "ingest_checkpoints", "source_alt_names",
        "coverage_cells", "coverage_builds", "snapshot_checks",
        "region_releases", "regions", "unit_admissions",
        "api_usage_events", "api_rate_counters", "api_keys",
    ]
    conn.execute("TRUNCATE " + ", ".join(tables) + " CASCADE")
    conn.commit()
