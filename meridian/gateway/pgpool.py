"""Bounded process-local Postgres pool for the gateway (#10).

``meridian.db.connect`` opens a new TCP session every call. Auth, rate
limit, and usage metering must not do that on the event loop, and must
not open a second connection per request. This module is a semaphore
+ idle list around ``connect()`` — no extra dependency.

Checkouts are blocking; callers must run them in a worker thread
(``starlette.concurrency.run_in_threadpool``).
"""
from __future__ import annotations

import logging
import os
import queue
import threading
import time
from typing import Any, Callable

log = logging.getLogger("meridian.gateway.pgpool")


def pool_size() -> int:
    try:
        return max(1, min(32, int(os.environ.get(
            "MERIDIAN_GATEWAY_POOL_SIZE", "8"))))
    except ValueError:
        return 8


class GatewayPool:
    def __init__(self, factory: Callable[[], Any], size: int | None = None):
        self._factory = factory
        self.size = size if size is not None else pool_size()
        self._sem = threading.BoundedSemaphore(self.size)
        self._idle: list = []
        self._lock = threading.Lock()

    def acquire(self, timeout: float = 5.0):
        if not self._sem.acquire(timeout=timeout):
            raise RuntimeError(
                f"gateway pool exhausted ({self.size} connections)")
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
            except Exception:
                pass

    def release(self, conn, *, discard: bool = False) -> None:
        if conn is None:
            self._sem.release()
            return
        # Never park unittest.mock Magics in the idle list — a later
        # PostGIS test would then see revoked_at=MagicMock (truthy).
        if type(conn).__module__ in ("unittest.mock", "mock"):
            discard = True
        if os.environ.get("PYTEST_CURRENT_TEST"):
            discard = True
        if discard:
            try:
                conn.close()
            except Exception:
                pass
            self._sem.release()
            return
        try:
            conn.rollback()
        except Exception:
            try:
                conn.close()
            except Exception:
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


class UsageBuffer:
    """Best-effort usage events; one pooled connection flushes a batch."""

    def __init__(self, pool: GatewayPool, maxsize: int = 4096,
                 batch: int = 50, interval: float = 0.2):
        self._pool = pool
        self._q: queue.Queue = queue.Queue(maxsize=maxsize)
        self._batch = batch
        self._interval = interval
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._dropped = 0
        self._flushed = 0
        self._lock = threading.Lock()
        self.record = None  # set to ratelimit.record_usage

    def start(self) -> None:
        if self._thread is not None:
            return
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._loop, name="gw-usage-flush", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        t = self._thread
        if t is not None:
            t.join(timeout=2.0)
        self._thread = None

    def enqueue(self, **event) -> None:
        try:
            self._q.put_nowait(event)
        except queue.Full:
            with self._lock:
                self._dropped += 1

    def stats(self) -> dict:
        with self._lock:
            return {"queued": self._q.qsize(), "dropped": self._dropped,
                    "flushed": self._flushed}

    def _loop(self) -> None:
        while not self._stop.is_set():
            items: list[dict] = []
            try:
                items.append(self._q.get(timeout=self._interval))
            except queue.Empty:
                continue
            while len(items) < self._batch:
                try:
                    items.append(self._q.get_nowait())
                except queue.Empty:
                    break
            self._flush(items)

    def _flush(self, items: list[dict]) -> None:
        rec = self.record
        if rec is None or not items:
            return
        conn = None
        discard = False
        try:
            conn = self._pool.acquire()
            for ev in items:
                rec(conn, **ev)
            conn.commit()
            with self._lock:
                self._flushed += len(items)
        except Exception:
            discard = True
            log.debug("usage flush failed", exc_info=True)
        finally:
            if conn is not None:
                self._pool.release(conn, discard=discard)


def sleep_ms(ms: float) -> None:
    """Test helper."""
    time.sleep(ms / 1000.0)
