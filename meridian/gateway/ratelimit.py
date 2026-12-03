"""Postgres fixed-window rate limiting + usage metering (ADR-0015).

Concurrency-safe across workers: counters live in
api_rate_counters and are incremented with INSERT .. ON CONFLICT —
no read-modify-write races. Fixed windows may allow ~2x burst at
boundaries; documented limitation.
"""
from __future__ import annotations

import os
import time
from datetime import datetime, timezone

from psycopg.types.json import Jsonb  # noqa: F401  (kept for symmetry)

WINDOW_SECONDS = 60

# Operator-tunable retention (env). Usage events older than this are
# pruned by `meridian usage prune`; rate counters older than
# COUNTER_RETENTION are always safe to drop (windows are 60 s).
USAGE_RETENTION_DAYS = int(os.environ.get(
    "MERIDIAN_USAGE_RETENTION_DAYS", "30"))
COUNTER_RETENTION_HOURS = 24


def _window_start(now: float | None = None) -> datetime:
    ts = int(now if now is not None else time.time())
    ws = ts - (ts % WINDOW_SECONDS)
    return datetime.fromtimestamp(ws, tz=timezone.utc)


def check_and_increment(conn, key_id: str, family: str,
                        limit_rpm: int) -> tuple[bool, int, int]:
    """Atomically count this request. Returns (allowed, used, retry_after).
    allowed=False means the caller must emit 429."""
    ws = _window_start()
    now_ts = time.time()
    row = conn.execute(
        "INSERT INTO api_rate_counters (key_id, family, window_start,"
        " count) VALUES (%s,%s,%s,1)"
        " ON CONFLICT (key_id, family, window_start)"
        " DO UPDATE SET count = api_rate_counters.count + 1"
        " RETURNING count",
        (key_id, family, ws)).fetchone()
    used = row[0]
    if used <= limit_rpm:
        return True, used, 0
    retry = WINDOW_SECONDS - int(now_ts - ws.timestamp())
    return False, used, max(1, retry)


def record_usage(conn, *, key_id, key_prefix, family, method, path,
                 status, duration_ms) -> None:
    """Best-effort usage event; failures must not break requests."""
    try:
        conn.execute(
            "INSERT INTO api_usage_events (key_id, key_prefix, family,"
            " method, path, status, duration_ms)"
            " VALUES (%s,%s,%s,%s,%s,%s,%s)",
            (key_id, key_prefix, family, method, path[:500],
             int(status), int(duration_ms)))
    except Exception:
        conn.rollback()


def usage_summary(conn, *, since_hours: int = 24,
                  limit: int = 500) -> dict:
    """Operator-facing rollup: totals by family + top keys."""
    rows = conn.execute(
        "SELECT family, count(*), avg(duration_ms)::int,"
        " count(*) FILTER (WHERE status >= 400)"
        " FROM api_usage_events"
        " WHERE ts > clock_timestamp() - (%s || ' hours')::interval"
        " GROUP BY family ORDER BY count(*) DESC",
        (since_hours,)).fetchall()
    keys = conn.execute(
        "SELECT key_prefix, count(*),"
        " count(*) FILTER (WHERE status >= 400)"
        " FROM api_usage_events"
        " WHERE ts > clock_timestamp() - (%s || ' hours')::interval"
        " GROUP BY key_prefix ORDER BY count(*) DESC LIMIT %s",
        (since_hours, limit)).fetchall()
    rl = conn.execute(
        "SELECT count(*) FROM api_rate_counters"
        " WHERE window_start > clock_timestamp() - interval '1 hour'"
    ).fetchone()[0]
    return {
        "window_hours": since_hours,
        "by_family": [{"family": r[0], "requests": r[1],
                       "avg_ms": r[2], "errors": r[3]} for r in rows],
        "by_key": [{"prefix": r[0], "requests": r[1],
                    "errors": r[2]} for r in keys],
        "rate_counter_rows_last_hour": rl,
        "retention": {
            "usage_events_days": USAGE_RETENTION_DAYS,
            "rate_counters_hours": COUNTER_RETENTION_HOURS,
            "prune_command": "meridian usage prune",
        },
    }


def prune_usage(conn, *, days: int | None = None,
                batch: int = 5000,
                dry_run: bool = False) -> dict:
    """Bound api_usage_events / api_rate_counters growth.

    Deletes usage events older than `days` (default
    MERIDIAN_USAGE_RETENTION_DAYS) and rate-counter rows older than
    COUNTER_RETENTION_HOURS. Batched deletes keep each transaction
    short; api_keys are never touched. dry_run reports counts only.
    Returns rows deleted per table."""
    days = USAGE_RETENTION_DAYS if days is None else int(days)
    if days < 1:
        raise ValueError("retention days must be >= 1")
    out = {"dry_run": dry_run, "days": days,
           "usage_events": 0, "rate_counters": 0}

    def _count(table: str, where: str, params: tuple) -> int:
        return conn.execute(
            f"SELECT count(*) FROM {table} WHERE {where}",
            params).fetchone()[0]

    ue_where = ("ts < clock_timestamp() - (%s || ' days')::interval")
    rc_where = ("window_start < clock_timestamp() - (%s || ' hours')::interval")
    ue_params = (days,)
    rc_params = (COUNTER_RETENTION_HOURS,)

    if dry_run:
        out["usage_events"] = _count("api_usage_events", ue_where, ue_params)
        out["rate_counters"] = _count("api_rate_counters", rc_where, rc_params)
        return out

    # batched delete: ctid subselect keeps each statement bounded
    while True:
        cur = conn.execute(
            "DELETE FROM api_usage_events WHERE ctid IN ("
            "  SELECT ctid FROM api_usage_events WHERE " + ue_where +
            "  LIMIT %s)", ue_params + (batch,))
        n = cur.rowcount
        conn.commit()
        out["usage_events"] += n
        if n < batch:
            break
    cur = conn.execute(
        "DELETE FROM api_rate_counters WHERE window_start <"
        " clock_timestamp() - (%s || ' hours')::interval",
        rc_params)
    out["rate_counters"] = cur.rowcount
    conn.commit()
    return out
