"""Database connection budget helpers (exhaustion protection).

Process-local counters for open connections. Does not replace Postgres
``max_connections``; it prevents a single Meridian process from opening
unbounded client connections under load.
"""
from __future__ import annotations

import os
import threading
from contextlib import contextmanager


DEFAULT_MAX = 32


def max_connections() -> int:
    raw = os.environ.get("MERIDIAN_PG_MAX_CLIENT_CONNS", "").strip()
    if not raw:
        return DEFAULT_MAX
    try:
        n = int(raw)
    except ValueError:
        return DEFAULT_MAX
    return max(1, n)


class ConnectionBudget:
    """Thread-safe process-local connection budget."""

    def __init__(self, limit: int | None = None):
        self.limit = int(limit if limit is not None else max_connections())
        if self.limit < 1:
            raise ValueError("limit must be >= 1")
        self._lock = threading.Lock()
        self._open = 0
        self._peak = 0
        self._rejected = 0

    @property
    def open_count(self) -> int:
        with self._lock:
            return self._open

    def try_acquire(self) -> bool:
        with self._lock:
            if self._open >= self.limit:
                self._rejected += 1
                return False
            self._open += 1
            self._peak = max(self._peak, self._open)
            return True

    def release(self) -> None:
        with self._lock:
            if self._open > 0:
                self._open -= 1

    def snapshot(self) -> dict:
        with self._lock:
            return {
                "limit": self.limit,
                "open": self._open,
                "peak": self._peak,
                "rejected": self._rejected,
                "available": max(0, self.limit - self._open),
                "note": (
                    "Process-local budget — Postgres max_connections is separate"
                ),
            }

    @contextmanager
    def slot(self):
        if not self.try_acquire():
            raise RuntimeError(
                f"connection budget exhausted ({self.limit}); "
                "refusing new client connection"
            )
        try:
            yield
        finally:
            self.release()


# Shared default for gateway / CLI when wired.
DEFAULT_BUDGET = ConnectionBudget()
