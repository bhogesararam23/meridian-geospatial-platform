"""Workflow worker: claims stages, executes activities, heartbeats.

Delivery is at-least-once. Activities receive a context object and must
be idempotent — the engine guarantees safe retry/reclaim semantics, the
activity guarantees safe re-execution.
"""
from __future__ import annotations

import logging
import threading
import time
import traceback
import uuid
from types import SimpleNamespace
from typing import Callable

from ..observability import get_logger as _obs_logger, timed as _timed
from .engine import Engine
from .errors import PermanentError, RetryableError, WorkflowError


def _utcnow():
    from datetime import datetime, timezone
    return datetime.now(timezone.utc)

log = _obs_logger("meridian.workflow.worker")


class _Heartbeat:
    """Background lease renewal while an activity runs."""

    def __init__(self, engine: Engine, stage_id: str, worker_id: str,
                 lease_ttl: float):
        self.engine, self.stage_id, self.worker_id = engine, stage_id, worker_id
        self.interval = max(1.0, lease_ttl / 3)
        self._stop = threading.Event()
        self.lost = threading.Event()
        self._t: threading.Thread | None = None

    def __enter__(self):
        self._t = threading.Thread(target=self._run, daemon=True)
        self._t.start()
        return self

    def _run(self):
        while not self._stop.wait(self.interval):
            try:
                if not self.engine.heartbeat(self.stage_id, self.worker_id):
                    self.lost.set()
                    return
            except Exception:  # noqa: BLE001 — transient DB error; keep trying
                log.warning("heartbeat failed for stage %s", self.stage_id,
                            exc_info=True)

    def __exit__(self, *exc):
        self._stop.set()
        if self._t:
            self._t.join(timeout=2)


class Worker:
    def __init__(self, engine: Engine, worker_id: str | None = None,
                 lease_ttl: float = 60.0, conn_factory: Callable | None = None):
        self.engine = engine
        self.worker_id = worker_id or f"worker-{uuid.uuid4().hex[:8]}"
        self.lease_ttl = lease_ttl
        # conn_factory lets heartbeat use its own connection so the worker's
        # main conn isn't tied up; defaults to the engine's conn.
        self.conn_factory = conn_factory

    def _activity_for(self, kind: str, stage: str) -> Callable:
        pipeline = self.engine.pipelines.get(kind)
        if not pipeline:
            raise PermanentError(f"no pipeline registered for kind {kind!r}")
        for sd in pipeline:
            if sd.name == stage:
                if sd.fn is None:
                    raise PermanentError(f"stage {stage!r} has no activity")
                return sd.fn
        raise PermanentError(f"stage {stage!r} not in pipeline {kind!r}")

    def run_stage(self, claimed) -> dict:
        """Execute one claimed stage end-to-end (heartbeat + complete/fail)."""
        fn = self._activity_for(claimed.kind, claimed.stage)
        ctx = SimpleNamespace(
            conn=self.engine.conn, engine=self.engine,
            workflow_id=claimed.workflow_id, stage_id=claimed.stage_id,
            stage=claimed.stage, seq=claimed.seq, attempt=claimed.attempt,
            input=claimed.input,
            prior_outputs=self.engine.prior_outputs(claimed.workflow_id),
            worker_id=self.worker_id)
        metric = f"workflow.stage.{claimed.stage}"
        try:
            with _Heartbeat(self.engine, claimed.stage_id, self.worker_id,
                            self.lease_ttl) as hb:
                with _timed(metric):
                    output = fn(ctx) or {}
            log.info("stage completed",
                     extra={"workflow_id": claimed.workflow_id,
                            "stage": claimed.stage,
                            "attempt": claimed.attempt})
            if hb.lost.is_set():
                # lease was lost mid-run; do not complete — another worker
                # owns the stage now. Report as retryable failure attempt.
                self.engine.fail(claimed.stage_id, self.worker_id,
                                 {"error": "lease lost during execution",
                                  "category": "lease_lost"}, retryable=True)
                return {"stage_id": claimed.stage_id, "status": "lease_lost"}
            self.engine.complete(claimed.stage_id, self.worker_id, output)
            return {"stage_id": claimed.stage_id, "status": "completed",
                    "output": output}
        except PermanentError as exc:
            log.warning("stage dead (permanent)",
                        extra={"workflow_id": claimed.workflow_id,
                               "stage": claimed.stage,
                               "attempt": claimed.attempt,
                               "error_category": "permanent"})
            self.engine.fail(claimed.stage_id, self.worker_id,
                             {"error": str(exc), "category": "permanent",
                              "trace": traceback.format_exc()[-2000:]},
                             retryable=False)
            return {"stage_id": claimed.stage_id, "status": "dead"}
        except RetryableError as exc:
            log.warning("stage retry scheduled",
                        extra={"workflow_id": claimed.workflow_id,
                               "stage": claimed.stage,
                               "attempt": claimed.attempt,
                               "error_category": "retryable"})
            self.engine.fail(claimed.stage_id, self.worker_id,
                             {"error": str(exc), "category": "retryable",
                              "trace": traceback.format_exc()[-2000:]},
                             retryable=True)
            return {"stage_id": claimed.stage_id, "status": "retry_scheduled"}
        except Exception as exc:  # noqa: BLE001 — unknown → retryable
            self.engine.fail(claimed.stage_id, self.worker_id,
                             {"error": str(exc), "category": "unknown",
                              "trace": traceback.format_exc()[-2000:]},
                             retryable=True)
            log.exception("stage %s failed", claimed.stage_id)
            return {"stage_id": claimed.stage_id, "status": "retry_scheduled"}

    def run_once(self) -> dict | None:
        """Claim and run at most one stage. Returns result or None."""
        claimed = self.engine.claim(self.worker_id, self.lease_ttl)
        if claimed is None:
            return None
        return self.run_stage(claimed)

    def run_loop(self, max_stages: int | None = None,
                 max_wait_s: float = 600.0) -> int:
        """Drain claimable work until the queue is empty (or max_stages).
        Waits for scheduled retries (next_attempt_at) up to max_wait_s.
        Returns count of stages executed."""
        import time as _t
        n = 0
        deadline = _t.monotonic() + max_wait_s
        while max_stages is None or n < max_stages:
            res = self.run_once()
            if res is None:
                nxt = self.engine.conn.execute(
                    "SELECT min(next_attempt_at) FROM workflow_stages"
                    " WHERE status='pending' AND next_attempt_at"
                    " IS NOT NULL AND next_attempt_at > clock_timestamp()"
                ).fetchone()[0]
                if nxt is None or _t.monotonic() >= deadline:
                    break
                delay = max(0.05, min(5.0, (nxt - _utcnow()).total_seconds()))
                _t.sleep(delay)
                continue
            n += 1
        return n

    def run_daemon(self, poll_interval: float = 1.0,
                   max_stages: int | None = None) -> int:
        """Long-running worker: poll forever (or until max_stages) even when
        the queue is momentarily empty."""
        n = 0
        while max_stages is None or n < max_stages:
            res = self.run_once()
            if res is None:
                time.sleep(poll_interval)
                continue
            n += 1
        return n
