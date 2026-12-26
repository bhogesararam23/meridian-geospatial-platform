"""Postgres fixed-window rate limiting + usage metering (ADR-0015).

Concurrency-safe across workers: counters live in
api_rate_counters and are incremented with INSERT .. ON CONFLICT —
no read-modify-write races. Fixed windows may allow ~2x burst at
boundaries; documented limitation.

Optional reservation batching (`MERIDIAN_RATELIMIT_RESERVE`, default 1):
a worker may claim K counts in one upsert and serve K-1 further requests
from a process-local bucket for the same window. The shared Postgres
counter remains authoritative — this is not a cache of the limit state.
See docs/engineering/RATE_LIMIT_REDESIGN.md.
"""
from __future__ import annotations

import os
import threading
import time
from datetime import datetime, UTC
from collections.abc import Mapping
from typing import Any

from psycopg.types.json import Jsonb  # noqa: F401  (kept for symmetry)

WINDOW_SECONDS = 60

# Operator-tunable retention (env). Usage events older than this are
# pruned by `meridian usage prune`; rate counters older than
# COUNTER_RETENTION are always safe to drop (windows are 60 s).
USAGE_RETENTION_DAYS = int(os.environ.get(
    "MERIDIAN_USAGE_RETENTION_DAYS", "30"))
COUNTER_RETENTION_HOURS = 24

# (key_id, family, window_epoch) -> remaining local reservations
_RESERVE_LOCK = threading.Lock()
_RESERVE: dict[tuple, int] = {}


def reserve_size() -> int:
    """How many counter units to claim per Postgres round-trip.

    1 = CURRENT behaviour (one upsert per request). Values >1 reduce
    write amplification; the aggregate across workers still cannot
    under-count. Upper bound 64 keeps overclaim refunds small.
    """
    raw = os.environ.get("MERIDIAN_RATELIMIT_RESERVE", "1")
    try:
        return max(1, min(64, int(raw)))
    except ValueError:
        return 1


def clear_reservations() -> None:
    """Test helper: drop process-local reservation buckets."""
    with _RESERVE_LOCK:
        _RESERVE.clear()


def reservation_snapshot() -> dict:
    """Process-local reservation bucket sizes (ops / metrics).

    Does not read Postgres. Keys are ``key_id|family|window_epoch``.
    Empty when ``MERIDIAN_RATELIMIT_RESERVE`` is 1 or no claims have
    been stashed in this worker.
    """
    with _RESERVE_LOCK:
        buckets = {
            f"{kid}|{fam}|{epoch}": rem
            for (kid, fam, epoch), rem in _RESERVE.items()
            if rem > 0
        }
    return {
        "reserve_size": reserve_size(),
        "bucket_count": len(buckets),
        "units_held": sum(buckets.values()),
        "buckets": buckets,
    }


def _window_start(now: float | None = None) -> datetime:
    ts = int(now if now is not None else time.time())
    ws = ts - (ts % WINDOW_SECONDS)
    return datetime.fromtimestamp(ws, tz=UTC)


def _retry_after(now_ts: float, ws: datetime) -> int:
    return max(1, WINDOW_SECONDS - int(now_ts - ws.timestamp()))


def _upsert_add(conn, key_id: str, family: str, ws: datetime,
                n: int) -> int:
    row = conn.execute(
        "INSERT INTO api_rate_counters (key_id, family, window_start,"
        " count) VALUES (%s,%s,%s,%s)"
        " ON CONFLICT (key_id, family, window_start)"
        " DO UPDATE SET count = api_rate_counters.count + EXCLUDED.count"
        " RETURNING count",
        (key_id, family, ws, n)).fetchone()
    return int(row[0])


def _refund(conn, key_id: str, family: str, ws: datetime, n: int) -> None:
    if n <= 0:
        return
    conn.execute(
        "UPDATE api_rate_counters SET count = GREATEST(0, count - %s)"
        " WHERE key_id=%s AND family=%s AND window_start=%s",
        (n, key_id, family, ws))


def _drop_stale_reservations(current_epoch: int) -> int:
    """Drop process-local buckets whose window_epoch is not current.

    Prevents unbounded growth of ``_RESERVE`` across successive windows
    when workers idle after a burst. Returns number of slots removed.
    """
    with _RESERVE_LOCK:
        dead = [slot for slot in _RESERVE if slot[2] != current_epoch]
        for slot in dead:
            del _RESERVE[slot]
        return len(dead)


def purge_stale_reservations(now: float | None = None) -> dict:
    """Ops helper: drop all process-local buckets not in the current window.

    Safe to call from metrics/admin paths. Does not touch Postgres.
    """
    ws = _window_start(now)
    epoch = int(ws.timestamp())
    removed = _drop_stale_reservations(epoch)
    snap = reservation_snapshot()
    return {
        "ok": True,
        "current_window_epoch": epoch,
        "removed": removed,
        "units_held": snap["units_held"],
        "bucket_count": snap["bucket_count"],
        "note": "Process-local only — shared Postgres counters unchanged",
    }


def check_and_increment(conn, key_id: str, family: str,
                        limit_rpm: int) -> tuple[bool, int, int]:
    """Atomically count this request. Returns (allowed, used, retry_after).
    allowed=False means the caller must emit 429."""
    ws = _window_start()
    now_ts = time.time()
    k = reserve_size()
    slot = (key_id, family, int(ws.timestamp()))
    # Cheap hygiene: drop leftover buckets from prior windows (any reserve).
    _drop_stale_reservations(slot[2])

    if k == 1:
        used = _upsert_add(conn, key_id, family, ws, 1)
        if used <= limit_rpm:
            return True, used, 0
        # Align with reserve>1: do not leave denied units in the shared
        # counter (429 storms would otherwise inflate count far past the
        # limit and diverge from reservation-mode refund semantics).
        _refund(conn, key_id, family, ws, 1)
        return False, used - 1, _retry_after(now_ts, ws)

    with _RESERVE_LOCK:
        local = _RESERVE.get(slot, 0)
        if local > 0:
            _RESERVE[slot] = local - 1
            # used is unknown precisely without a read; report limit
            # when locally serving so headers stay honest-ish
            return True, max(1, limit_rpm - local + 1), 0

    # Claim K from Postgres, then keep (usable-1) locally if under the cap.
    used = _upsert_add(conn, key_id, family, ws, k)
    prev = used - k
    if prev >= limit_rpm:
        _refund(conn, key_id, family, ws, k)
        return False, prev, _retry_after(now_ts, ws)

    # How many of this claim are within the limit.
    usable = min(k, limit_rpm - prev)
    overclaim = k - usable
    if overclaim > 0:
        _refund(conn, key_id, family, ws, overclaim)
        used = prev + usable
    # Consume one for this request; stash only the remainder of *this* claim.
    keep = max(0, usable - 1)
    with _RESERVE_LOCK:
        _RESERVE[slot] = _RESERVE.get(slot, 0) + keep
    return True, min(used, limit_rpm), 0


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
        "local_reservations": reservation_snapshot(),
        "retention": {
            "usage_events_days": USAGE_RETENTION_DAYS,
            "rate_counters_hours": COUNTER_RETENTION_HOURS,
            "prune_command": "meridian usage prune",
        },
    }


def fairness_from_usage(summary: dict | None, *,
                        dominant_share: float = 0.8) -> dict:
    """Fairness / abuse heuristics over a ``usage_summary``-shaped dict.

    Pure function — no Postgres. Flags a key as dominant when its share
    of requests exceeds ``dominant_share``. Does not invent traffic or
    change production reserve defaults.
    """
    if not isinstance(summary, Mapping):
        summary = {}
    keys = list(summary.get("by_key") or [])
    total = 0
    rows: list[dict[str, Any]] = []
    for k in keys:
        if not isinstance(k, Mapping):
            continue
        try:
            req = int(k.get("requests") or 0)
        except (TypeError, ValueError):
            req = 0
        try:
            err = int(k.get("errors") or 0)
        except (TypeError, ValueError):
            err = 0
        total += max(0, req)
        rows.append({
            "prefix": k.get("prefix"),
            "requests": req,
            "errors": err,
        })
    rows.sort(key=lambda r: int(r["requests"] or 0), reverse=True)
    shares: list[dict[str, Any]] = []
    for r in rows:
        share = (r["requests"] / total) if total else 0.0
        shares.append({
            **r,
            "share": round(share, 6),
            "error_rate": (
                round(r["errors"] / r["requests"], 6)
                if r["requests"] else None
            ),
        })
    dominant = [s for s in shares if s["share"] >= float(dominant_share)]
    # Herfindahl-Hirschman Index on request shares (0..1).
    hhi = sum(s["share"] ** 2 for s in shares) if shares else 0.0
    return {
        "key_count": len(shares),
        "total_requests": total,
        "dominant_share_threshold": float(dominant_share),
        "dominant_keys": dominant,
        "has_dominant_key": bool(dominant),
        "hhi": round(hhi, 6),
        "top_keys": shares[:10],
        "local_reservations": (
            summary.get("local_reservations")
            if isinstance(summary.get("local_reservations"), Mapping)
            else None
        ),
        "note": (
            "Heuristic fairness report only — does not throttle keys or "
            "change MERIDIAN_RATELIMIT_RESERVE defaults."
        ),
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
            f"SELECT count(*) FROM {table} WHERE {where}",  # nosec B608  # noqa: S608 — table/where are internal literals; values bound via %s params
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
            "DELETE FROM api_usage_events WHERE ctid IN ("  # nosec B608  # noqa: S608 — WHERE clause is a module constant; values bound via %s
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
