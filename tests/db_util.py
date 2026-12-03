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


def truncate_canonical(conn) -> None:
    """Reset canonical tables between tests (keeps schema_migrations)."""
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
    ]
    conn.execute("TRUNCATE " + ", ".join(tables) + " CASCADE")
    conn.commit()
