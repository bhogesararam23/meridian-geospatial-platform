"""Postgres connection management and versioned migration runner (M2/GEO-0004)."""
from __future__ import annotations

import hashlib
import logging
import os
import threading
from pathlib import Path
from typing import Any
from collections.abc import Callable

log = logging.getLogger("meridian.db")

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"


def dsn_from_env(**kwargs) -> str:
    """Build a libpq DSN from MERIDIAN_PG_* env vars. No credentials in code.

    Extra keyword arguments are passed to ``psycopg.conninfo.make_conninfo``
    (e.g. ``connect_timeout``).
    """
    from psycopg.conninfo import make_conninfo

    user = os.environ.get("MERIDIAN_PG_USER", "meridian")
    password = os.environ.get("MERIDIAN_PG_PASSWORD")
    db = os.environ.get("MERIDIAN_PG_DB", "meridian")
    host = os.environ.get("MERIDIAN_PG_HOST", "127.0.0.1")
    port = os.environ.get("MERIDIAN_PG_PORT", "5432")
    if not password:
        raise RuntimeError(
            "MERIDIAN_PG_PASSWORD is not set; copy .env.example to .env or export env vars"
        )
    return make_conninfo(
        host=host,
        port=port,
        dbname=db,
        user=user,
        password=password,
        **kwargs,
    )


def connect(dsn: str | None = None):
    import psycopg

    use_budget = os.environ.get("MERIDIAN_PG_BUDGET", "").strip().lower() in (
        "1", "true", "yes", "on",
    )
    if use_budget:
        from . import db_budget
        if not db_budget.DEFAULT_BUDGET.try_acquire():
            raise RuntimeError(
                "MERIDIAN_PG_BUDGET exhausted "
                f"({db_budget.DEFAULT_BUDGET.limit}); refusing connect"
            )
        try:
            conn = psycopg.connect(dsn or dsn_from_env(), autocommit=False)
        except BaseException:
            db_budget.DEFAULT_BUDGET.release()
            raise
        # Release budget when the connection is closed.
        _orig_close = conn.close

        def _close_and_release():
            try:
                _orig_close()
            finally:
                db_budget.DEFAULT_BUDGET.release()

        conn.close = _close_and_release  # type: ignore[method-assign]
        return conn
    return psycopg.connect(dsn or dsn_from_env(), autocommit=False)


def env_pool_size(env_key: str, default: str, *, cap: int = 32) -> int:
    try:
        return max(1, min(cap, int(os.environ.get(env_key, default))))
    except ValueError:
        return max(1, min(cap, int(default)))


class ProcessLocalPool:
    """Bounded process-local pool around ``connect()`` (#10, #58).

    Semaphore + idle list — no extra dependency. Blocking acquire; safe for
    worker threads (federated search fan-out, gateway auth metering).
    """

    def __init__(self, factory: Callable[[], Any], size: int):
        self._factory = factory
        self.size = size
        self._sem = threading.BoundedSemaphore(self.size)
        self._idle: list = []
        self._lock = threading.Lock()

    def acquire(self, timeout: float = 5.0):
        if not self._sem.acquire(timeout=timeout):
            raise RuntimeError(
                f"connection pool exhausted ({self.size} connections)")
        with self._lock:
            if self._idle:
                return self._idle.pop()
        try:
            return self._factory()
        except BaseException:
            self._sem.release()
            raise

    def drain_idle(self) -> None:
        with self._lock:
            leftover = list(self._idle)
            self._idle.clear()
        for c in leftover:
            try:
                c.close()
            except Exception:  # noqa: S110 — best-effort close of idle conn
                pass

    def release(self, conn, *, discard: bool = False) -> None:
        if conn is None:
            self._sem.release()
            return
        if type(conn).__module__ in ("unittest.mock", "mock"):
            discard = True
        if discard:
            try:
                conn.close()
            except Exception:  # noqa: S110 — best-effort close of discarded conn
                pass
            self._sem.release()
            return
        try:
            conn.rollback()
        except Exception:
            try:
                conn.close()
            except Exception:  # noqa: S110 — best-effort close after rollback failure
                pass
            self._sem.release()
            return
        with self._lock:
            self._idle.append(conn)
        self._sem.release()

    def snapshot(self) -> dict:
        with self._lock:
            idle = len(self._idle)
        return {"size": self.size, "idle": idle}


_SEARCH_FED_POOL: ProcessLocalPool | None = None
_SEARCH_FED_POOL_LOCK = threading.Lock()


def search_federation_pool_size() -> int:
    return env_pool_size("MERIDIAN_SEARCH_FEDERATION_POOL_SIZE", "4")


def search_federation_pool() -> ProcessLocalPool:
    global _SEARCH_FED_POOL
    if _SEARCH_FED_POOL is None:
        with _SEARCH_FED_POOL_LOCK:
            if _SEARCH_FED_POOL is None:
                _SEARCH_FED_POOL = ProcessLocalPool(
                    connect, size=search_federation_pool_size())
    return _SEARCH_FED_POOL


def reset_search_federation_pool_for_tests() -> None:
    """Drop the singleton so unit tests can substitute a custom pool."""
    global _SEARCH_FED_POOL
    with _SEARCH_FED_POOL_LOCK:
        if _SEARCH_FED_POOL is not None:
            _SEARCH_FED_POOL.drain_idle()
        _SEARCH_FED_POOL = None


_SCHEMA_MIGRATIONS_DDL = (
    "CREATE TABLE IF NOT EXISTS schema_migrations ("
    "version text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now(),"
    "checksum text NOT NULL)"
)


def applied_versions(conn) -> dict[str, str]:
    conn.execute(_SCHEMA_MIGRATIONS_DDL)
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
    # Serialise concurrent migrators (e.g. compose one-shot racing a
    # manual `db migrate`): without it two runners can both pass the
    # applied-check and collide on the schema_migrations PK.
    #
    # The lock is TRANSACTION-scoped (pg_advisory_xact_lock) and migrate()
    # ends its own transaction. It used to be a session-level
    # pg_advisory_lock "released on connection close", but CLI commands
    # keep their connection open for the life of the process
    # (`workflow run --daemon`), so the first daemon held the lock forever
    # and every later CLI call hung in pg_advisory_lock (GEO-0011:
    # observed 700+ s). Commit/rollback below guarantees release.
    try:
        with conn.transaction():
            conn.execute("SELECT pg_advisory_xact_lock(%s)",
                         (0x4D455249,))  # 'MERI'
            # table creation and the applied-set read happen INSIDE the
            # lock (applied_versions() commits, which would drop it, and
            # concurrent CREATE TABLE IF NOT EXISTS can itself collide)
            conn.execute(_SCHEMA_MIGRATIONS_DDL)
            applied = {r[0]: r[1] for r in conn.execute(
                "SELECT version, checksum FROM schema_migrations")}
            done: list[str] = []
            for path in files:
                version = path.stem
                checksum = hashlib.sha256(path.read_bytes()).hexdigest()
                if version in applied:
                    if applied[version] != checksum:
                        raise RuntimeError(
                            f"migration {version} checksum changed after "
                            "apply; migrations are immutable — add a new "
                            "migration instead"
                        )
                    continue
                sql = path.read_text(encoding="utf-8")
                with conn.transaction():
                    conn.execute(sql)
                    conn.execute(
                        "INSERT INTO schema_migrations (version, checksum)"
                        " VALUES (%s, %s)", (version, checksum))
                done.append(version)
        conn.commit()          # ends the transaction -> releases the lock
        return done
    except BaseException:
        conn.rollback()        # never leave the lock to a dangling txn
        raise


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
