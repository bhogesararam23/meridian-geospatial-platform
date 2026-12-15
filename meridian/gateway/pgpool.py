"""Bounded process-local Postgres pool for the gateway (#10).

``meridian.db.connect`` opens a new TCP session every call. Auth, rate
limit, and usage metering must not do that on the event loop, and must
not open a second connection per request. The pool implementation lives
in ``meridian.db.ProcessLocalPool``; this module re-exports it.

Checkouts are blocking; callers must run them in a worker thread
(``starlette.concurrency.run_in_threadpool``).
"""
from __future__ import annotations

import logging
import queue
import threading
import time

from ..db import ProcessLocalPool as GatewayPool, env_pool_size

log = logging.getLogger("meridian.gateway.pgpool")


def pool_size() -> int:
    return env_pool_size("MERIDIAN_GATEWAY_POOL_SIZE", "8")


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