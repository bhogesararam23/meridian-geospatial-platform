"""Postgres connection management and versioned migration runner (M2/GEO-0004)."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path

MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / "db" / "migrations"


def dsn_from_env() -> str:
    """Build a libpq DSN from MERIDIAN_PG_* env vars. No credentials in code."""
    user = os.environ.get("MERIDIAN_PG_USER", "meridian")
    password = os.environ.get("MERIDIAN_PG_PASSWORD")
    db = os.environ.get("MERIDIAN_PG_DB", "meridian")
    host = os.environ.get("MERIDIAN_PG_HOST", "127.0.0.1")
    port = os.environ.get("MERIDIAN_PG_PORT", "5432")
    if not password:
        raise RuntimeError(
            "MERIDIAN_PG_PASSWORD is not set; copy .env.example to .env or export env vars"
        )
    return f"host={host} port={port} dbname={db} user={user} password={password}"


def connect(dsn: str | None = None):
    import psycopg

    return psycopg.connect(dsn or dsn_from_env(), autocommit=False)


def applied_versions(conn) -> dict[str, str]:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations ("
        "version text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now(),"
        "checksum text NOT NULL)"
    )
    conn.commit()
    return {
        r[0]: r[1]
        for r in conn.execute("SELECT version, checksum FROM schema_migrations")
    }


def migrate(conn, migrations_dir: Path = MIGRATIONS_DIR) -> list[str]:
    """Apply pending migrations in filename order. Returns applied versions.

    Each migration runs in its own transaction together with its
    schema_migrations row, so an interrupted migration leaves no partial state.
    A checksum mismatch on an already-applied version is a hard error.
    """
    files = sorted(migrations_dir.glob("*.sql"))
    # serialise concurrent migrators (e.g. compose one-shot racing a
    # manual `db migrate`): session-level advisory lock, released on
    # connection close. Without it two runners can both pass the
    # applied-check and collide on the schema_migrations PK.
    conn.execute("SELECT pg_advisory_lock(%s)",
                 (0x4D455249,))  # 'MERI'
    applied = applied_versions(conn)
    done: list[str] = []
    for path in files:
        version = path.stem
        checksum = hashlib.sha256(path.read_bytes()).hexdigest()
        if version in applied:
            if applied[version] != checksum:
                raise RuntimeError(
                    f"migration {version} checksum changed after apply; "
                    "migrations are immutable — add a new migration instead"
                )
            continue
        sql = path.read_text(encoding="utf-8")
        with conn.transaction():
            conn.execute(sql)
            conn.execute(
                "INSERT INTO schema_migrations (version, checksum) VALUES (%s, %s)",
                (version, checksum),
            )
        done.append(version)
    return done


def migration_status(conn) -> list[dict]:
    applied = applied_versions(conn)
    rows = []
    for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
        version = path.stem
        checksum = hashlib.sha256(path.read_bytes()).hexdigest()
        rows.append(
            {
                "version": version,
                "applied": version in applied,
                "checksum_ok": applied.get(version) == checksum if version in applied else None,
            }
        )
    return rows
