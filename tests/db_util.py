"""Shared DB fixture for DB-backed tests.

WARNING: tests TRUNCATE canonical tables. Always point MERIDIAN_PG_DB at a
disposable database (e.g. ``meridian_test``), never at pilot/production state.

PostGIS availability:
- ``MERIDIAN_PG_OPTIONAL=1`` — skip ``@requires_pg`` tests when PostGIS is down.
- ``MERIDIAN_REQUIRE_DB=1`` (CI) — treat unavailable PostGIS as a hard failure.

Migrations run via the pytest session fixture ``pg_schema`` in ``conftest.py``,
or by calling ``migrate_scratch_schema()`` explicitly — never at import time.
"""
from __future__ import annotations

import functools
import os
import unittest

_SCHEMA_MIGRATED = False


def _env_truthy(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in ("1", "true", "yes", "on")


def pg_available(*, connect_timeout_s: int = 2) -> tuple[bool, str]:
    """Probe PostGIS with a short connect timeout (default 2s).

    Does not run schema migrations — use ``migrate_scratch_schema()`` or the
  ``pg_schema`` pytest fixture.
    """
    try:
        import psycopg
        from meridian.db import dsn_from_env

        timeout = max(1, int(connect_timeout_s))
        dsn = dsn_from_env(connect_timeout=timeout)
        conn = psycopg.connect(dsn, autocommit=False)
        try:
            conn.execute("SELECT PostGIS_Version()")
            conn.commit()
        finally:
            conn.close()
        return True, ""
    except Exception as exc:  # noqa: BLE001
        return False, str(exc)


def _pg_help() -> str:
    return (
        "Start: docker compose up -d (needs MERIDIAN_PG_PASSWORD env). "
        "For offline runs set MERIDIAN_PG_OPTIONAL=1."
    )


def _handle_pg_unavailable(why: str) -> None:
    msg = f"PostGIS not available: {why}. {_pg_help()}"
    if _env_truthy("MERIDIAN_PG_OPTIONAL"):
        raise unittest.SkipTest(msg)
    raise RuntimeError(msg)


def _assert_pg_available() -> None:
    ok, why = pg_available()
    if not ok:
        _handle_pg_unavailable(why)


def migrate_scratch_schema() -> None:
    """Apply migrations once to the configured scratch database."""
    global _SCHEMA_MIGRATED
    if _SCHEMA_MIGRATED:
        return
    ok, why = pg_available()
    if not ok:
        if _env_truthy("MERIDIAN_REQUIRE_DB"):
            _handle_pg_unavailable(why)
        return
    from meridian.db import connect, migrate

    conn = connect()
    try:
        assert_scratch_db(conn)
        migrate(conn)
        conn.commit()
        _SCHEMA_MIGRATED = True
    finally:
        conn.close()


def requires_pg(obj):
    """Mark a unittest class (or function) as needing PostGIS."""
    if isinstance(obj, type):
        return _requires_pg_class(obj)
    return _requires_pg_function(obj)


def _requires_pg_class(cls: type) -> type:
    if getattr(cls, "__meridian_requires_pg__", False):
        return cls
    cls.__meridian_requires_pg__ = True

    original = cls.__dict__.get("setUpClass")

    @classmethod
    def setUpClass(klass):
        _assert_pg_available()
        migrate_scratch_schema()
        if original is not None:
            if isinstance(original, classmethod):
                original.__func__(klass)
            else:
                original(klass)
        else:
            super(cls, klass).setUpClass()

    cls.setUpClass = setUpClass
    return cls


def _requires_pg_function(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        _assert_pg_available()
        migrate_scratch_schema()
        return func(*args, **kwargs)

    return wrapper


def fresh_conn():
    from meridian.db import connect

    return connect()


def assert_scratch_db(conn) -> str:
    """Refuse destructive test operations against a non-scratch DB.

    Returns the database name. A database qualifies as scratch when
    its name contains 'test' (e.g. ``meridian_test``) or when
    MERIDIAN_SCRATCH_OK=1 is set explicitly. This guard exists because
    a truncate once erased the M5 pilot state (GEO-0008 incident)."""
    name = conn.execute("SELECT current_database()").fetchone()[0]
    if "test" in name.lower() or os.environ.get("MERIDIAN_SCRATCH_OK") == "1":
        return name
    raise RuntimeError(
        f"refusing destructive test operation on database {name!r}: "
        "tests truncate canonical tables and must run against a "
        "scratch database (name containing 'test', or set "
        "MERIDIAN_SCRATCH_OK=1 to override deliberately)"
    )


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