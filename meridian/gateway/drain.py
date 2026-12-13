"""Graceful drain flag for gateway shutdown (process-local).

When draining, new non-health requests should be rejected with 503
while in-flight work finishes. Wired optionally by middleware.
"""
from __future__ import annotations

import threading
import time

_lock = threading.Lock()
_draining = False
_started_at: float | None = None


def begin_drain() -> dict:
    global _draining, _started_at
    with _lock:
        _draining = True
        if _started_at is None:
            _started_at = time.time()
        return _snapshot_unlocked()


def clear_drain() -> dict:
    global _draining, _started_at
    with _lock:
        _draining = False
        _started_at = None
        return _snapshot_unlocked()


def is_draining() -> bool:
    with _lock:
        return _draining


def _snapshot_unlocked() -> dict:
    age = None
    if _draining and _started_at is not None:
        age = round(time.time() - _started_at, 3)
    return {
        "draining": _draining,
        "drain_age_s": age,
        "note": "Process-local drain flag — not a cluster orchestrator",
    }


def snapshot() -> dict:
    with _lock:
        return _snapshot_unlocked()
