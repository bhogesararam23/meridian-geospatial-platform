"""Postgres fixed-window rate limiting + usage metering (ADR-0015).

Concurrency-safe across workers: counters live in
api_rate_counters and are incremented with INSERT .. ON CONFLICT —
no read-modify-write races. Fixed windows may allow ~2x burst at
boundaries; documented limitation.
"""
from __future__ import annotations

import time
from datetime import datetime, timezone

from psycopg.types.json import Jsonb  # noqa: F401  (kept for symmetry)

WINDOW_SECONDS = 60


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
    }
