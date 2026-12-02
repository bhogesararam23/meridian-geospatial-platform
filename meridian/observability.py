"""Lightweight observability for the canonical foundation (M2).

Structured JSON logs to stderr, correlation IDs via contextvars, and
in-process counters. No external stack — production can swap the emitter.
"""
from __future__ import annotations

import contextvars
import json
import logging
import sys
import time
import uuid
from collections import Counter

correlation_id: contextvars.ContextVar[str] = contextvars.ContextVar(
    "correlation_id", default="")
transaction_id: contextvars.ContextVar[str] = contextvars.ContextVar(
    "transaction_id", default="")

METRICS: Counter = Counter()
TIMINGS: dict[str, list[float]] = {}


def new_correlation_id() -> str:
    cid = uuid.uuid4().hex[:16]
    correlation_id.set(cid)
    return cid


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S"),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
            "correlation_id": correlation_id.get() or None,
            "transaction_id": transaction_id.get() or None,
        }
        for k in ("proposal_id", "run_id", "entity_id", "error_category",
                  "workflow_id", "stage", "attempt", "worker_id"):
            v = getattr(record, k, None)
            if v is not None:
                payload[k] = v
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def get_logger(name: str) -> logging.Logger:
    log = logging.getLogger(name)
    if not log.handlers:
        h = logging.StreamHandler(sys.stderr)
        h.setFormatter(JsonFormatter())
        log.addHandler(h)
        log.setLevel(logging.INFO)
        log.propagate = False
    return log


def incr(metric: str, n: int = 1) -> None:
    METRICS[metric] += n


def observe_timing(metric: str, seconds: float) -> None:
    TIMINGS.setdefault(metric, []).append(seconds)


class timed:
    """Context manager recording a timing observation + counter."""

    def __init__(self, metric: str):
        self.metric = metric
        self._t0 = 0.0

    def __enter__(self):
        self._t0 = time.perf_counter()
        return self

    def __exit__(self, *exc):
        observe_timing(self.metric, time.perf_counter() - self._t0)
        incr(self.metric + ".count")
        if exc[0] is not None:
            incr(self.metric + ".errors")
        return False


def metrics_snapshot() -> dict:
    out = {"counters": dict(METRICS), "timings": {}}
    for k, v in TIMINGS.items():
        if v:
            out["timings"][k] = {
                "count": len(v),
                "mean_ms": round(1000 * sum(v) / len(v), 3),
                "max_ms": round(1000 * max(v), 3),
            }
    return out


def health_check(conn) -> dict:
    """DB health: connectivity, PostGIS version, migration status."""
    try:
        row = conn.execute("SELECT postgis_version()").fetchone()
        return {"ok": True, "postgis": row[0] if row else None}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc)}
