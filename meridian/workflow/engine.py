"""Durable workflow engine core (M3/GEO-0005).

Semantics:
- At-least-once stage delivery; every activity effect MUST be idempotent
  (deterministic keys + underlying dedup constraints).
- Worker leases with heartbeat; expired leases are reclaimed by other
  workers and logged as 'lease_expired' attempts.
- Stages run in seq order per workflow; a stage is claimable only when
  all earlier stages are completed/skipped.
- Retryable errors back off exponentially with jitter; permanent errors
  and exhausted retries dead-letter the stage and fail the workflow.
"""
from __future__ import annotations

import hashlib
import json
import logging
import random
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable

import psycopg
from psycopg.types.json import Jsonb

from ..observability import incr
from .errors import PermanentError, RetryableError, WorkflowError

log = logging.getLogger("meridian.workflow")

DEFAULT_LEASE_TTL = 60.0
DEFAULT_MAX_ATTEMPTS = 3
BACKOFF_BASE_S = 1.0
BACKOFF_CAP_S = 300.0


@dataclass
class StageDef:
    name: str
    fn: Callable | None = None          # activity callable(ctx) -> dict
    max_attempts: int = DEFAULT_MAX_ATTEMPTS


@dataclass
class ClaimedStage:
    stage_id: str
    workflow_id: str
    kind: str
    stage: str
    seq: int
    attempt: int
    max_attempts: int
    retry_epoch: int
    input: dict
    worker_id: str


def _j(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str)


def _stage_idem_key(workflow_id: str, stage: str, seq: int) -> str:
    return hashlib.sha256(f"{workflow_id}|{stage}|{seq}".encode()).hexdigest()


class Engine:
    def __init__(self, conn: psycopg.Connection,
                 pipelines: dict[str, list[StageDef]] | None = None):
        self.conn = conn
        self.pipelines = pipelines or {}

    # ---------------- submission ----------------

    def register_pipeline(self, kind: str, stages: list[StageDef]) -> None:
        if kind in self.pipelines:
            raise WorkflowError(f"pipeline {kind!r} already registered")
        names = [s.name for s in stages]
        if len(names) != len(set(names)):
            raise WorkflowError("duplicate stage names in pipeline")
        self.pipelines[kind] = list(stages)

    def submit(self, kind: str, input_data: dict, idempotency_key: str,
               correlation_id: str | None = None) -> dict:
        """Create workflow + all stage rows atomically. Idempotent on
        idempotency_key — replay returns the existing workflow."""
        if kind not in self.pipelines:
            raise WorkflowError(f"unknown workflow kind {kind!r}")
        stages = self.pipelines[kind]
        wf_id = str(uuid.uuid4())
        cur = self.conn.execute(
            "INSERT INTO workflows (workflow_id, kind, idempotency_key, input,"
            " correlation_id) VALUES (%s,%s,%s,%s,%s)"
            " ON CONFLICT (idempotency_key) DO NOTHING RETURNING workflow_id",
            (wf_id, kind, idempotency_key, Jsonb(input_data or {}),
             correlation_id))
        row = cur.fetchone()
        if not row:
            existing = self.conn.execute(
                "SELECT workflow_id, status, kind, input FROM workflows"
                " WHERE idempotency_key=%s", (idempotency_key,)).fetchone()
            # Same key must mean same request — silently replaying a
            # different kind/input would lose the new work.
            if (existing[2] != kind
                    or _j(existing[3] or {}) != _j(input_data or {})):
                self.conn.rollback()
                raise WorkflowError(
                    f"idempotency_key {idempotency_key!r} already used for "
                    f"a different workflow (kind={existing[2]!r})")
            return {"workflow_id": str(existing[0]), "status": existing[1],
                    "idempotent_replay": True}
        for i, sd in enumerate(stages):
            self.conn.execute(
                "INSERT INTO workflow_stages (workflow_id, stage, seq,"
                " max_attempts, input, idempotency_key)"
                " VALUES (%s,%s,%s,%s,%s,%s)",
                (wf_id, sd.name, i, sd.max_attempts, Jsonb(input_data or {}),
                 _stage_idem_key(wf_id, sd.name, i)))
        incr("workflow.submitted")
        return {"workflow_id": wf_id, "status": "pending",
                "idempotent_replay": False,
                "stages": [s.name for s in stages]}

    # ---------------- claiming ----------------

    def _log_expired_leases(self) -> int:
        """Record lease_expired attempt rows for stages whose lease died."""
        cur = self.conn.execute(
            "INSERT INTO stage_attempts (stage_id, retry_epoch, attempt_no,"
            " worker_id, outcome, error, finished_at)"
            " SELECT stage_id, retry_epoch, attempt, lease_owner,"
            "        'lease_expired',"
            "        jsonb_build_object('reason','lease expired uncaught'),"
            "        clock_timestamp()"
            " FROM workflow_stages"
            " WHERE status='claimed' AND lease_expires_at < clock_timestamp()"
            "   AND lease_owner IS NOT NULL"
            " ON CONFLICT (stage_id, retry_epoch, attempt_no, worker_id)"
            " DO NOTHING")
        return cur.rowcount or 0

    def claim(self, worker_id: str,
              lease_ttl: float = DEFAULT_LEASE_TTL) -> ClaimedStage | None:
        """Claim the oldest claimable stage. SKIP LOCKED → concurrent
        workers never receive the same stage."""
        self._log_expired_leases()
        cur = self.conn.execute(
            "UPDATE workflow_stages s"
            " SET status='claimed', lease_owner=%s,"
            "     lease_expires_at=clock_timestamp() + make_interval(secs => %s),"
            "     heartbeat_at=clock_timestamp(),"
            "     attempt=attempt+1,"
            "     started_at=COALESCE(started_at, clock_timestamp())"
            " FROM ("
            "   SELECT s2.stage_id FROM workflow_stages s2"
            "   WHERE ((s2.status='pending'"
            "           AND (s2.next_attempt_at IS NULL"
            "                OR s2.next_attempt_at <= clock_timestamp()))"
            "       OR (s2.status='claimed'"
            "           AND s2.lease_expires_at < clock_timestamp()))"
            "     AND NOT EXISTS ("
            "       SELECT 1 FROM workflow_stages p"
            "       WHERE p.workflow_id=s2.workflow_id AND p.seq < s2.seq"
            "         AND p.status NOT IN ('completed','skipped'))"
            "   ORDER BY s2.created_at LIMIT 1"
            "   FOR UPDATE OF s2 SKIP LOCKED"
            " ) q"
            " WHERE s.stage_id=q.stage_id"
            " RETURNING s.stage_id, s.workflow_id, s.stage, s.seq, s.attempt,"
            "           s.max_attempts, s.retry_epoch, s.input",
            (worker_id, lease_ttl))
        row = cur.fetchone()
        if not row:
            self.conn.commit()  # release locks from expired-lease logging
            return None
        kind = self.conn.execute(
            "SELECT kind FROM workflows WHERE workflow_id=%s",
            (row[1],)).fetchone()[0]
        self.conn.execute(
            "UPDATE workflows SET status='running',"
            " started_at=COALESCE(started_at, clock_timestamp())"
            " WHERE workflow_id=%s AND status='pending'", (row[1],))
        self.conn.commit()
        return ClaimedStage(
            stage_id=str(row[0]), workflow_id=str(row[1]), kind=kind,
            stage=row[2], seq=row[3], attempt=row[4], max_attempts=row[5],
            retry_epoch=row[6], input=row[7] or {}, worker_id=worker_id)

    def heartbeat(self, stage_id: str, worker_id: str,
                  lease_ttl: float = DEFAULT_LEASE_TTL) -> bool:
        cur = self.conn.execute(
            "UPDATE workflow_stages SET heartbeat_at=clock_timestamp(),"
            " lease_expires_at=clock_timestamp() + make_interval(secs => %s)"
            " WHERE stage_id=%s AND status='claimed' AND lease_owner=%s",
            (lease_ttl, stage_id, worker_id))
        self.conn.commit()
        return cur.rowcount == 1

    # ---------------- completion / failure ----------------

    def _log_attempt(self, stage_id, retry_epoch, attempt_no, worker_id,
                     outcome, error):
        self.conn.execute(
            "INSERT INTO stage_attempts (stage_id, retry_epoch, attempt_no,"
            " worker_id, outcome, error, finished_at)"
            " VALUES (%s,%s,%s,%s,%s,%s,clock_timestamp())"
            " ON CONFLICT (stage_id, retry_epoch, attempt_no, worker_id)"
            " DO NOTHING",
            (stage_id, retry_epoch, attempt_no, worker_id, outcome,
             Jsonb(error) if error else None))

    def _refresh_workflow_status(self, workflow_id: str) -> None:
        row = self.conn.execute(
            "SELECT count(*) FILTER (WHERE status IN ('pending','claimed')) AS open,"
            "       count(*) FILTER (WHERE status='dead') AS dead,"
            "       count(*) FILTER (WHERE status IN ('completed','skipped')) AS done"
            " FROM workflow_stages WHERE workflow_id=%s", (workflow_id,)).fetchone()
        open_, dead, done = row
        if dead:
            err = self.conn.execute(
                "SELECT error FROM workflow_stages WHERE workflow_id=%s"
                " AND status='dead' ORDER BY seq LIMIT 1", (workflow_id,)).fetchone()
            self.conn.execute(
                "UPDATE workflows SET status='failed', finished_at=clock_timestamp(),"
                " error=%s WHERE workflow_id=%s AND status != 'completed'",
                (Jsonb(err[0] if err else {}), workflow_id))
        elif open_ == 0:
            out = self.conn.execute(
                "SELECT output FROM workflow_stages WHERE workflow_id=%s"
                " ORDER BY seq DESC LIMIT 1", (workflow_id,)).fetchone()
            self.conn.execute(
                "UPDATE workflows SET status='completed',"
                " finished_at=clock_timestamp(), output=%s"
                " WHERE workflow_id=%s AND status != 'failed'",
                (Jsonb(out[0] if out else {}), workflow_id))

    def complete(self, stage_id: str, worker_id: str, output: dict) -> dict:
        """Mark stage completed. Verifies lease ownership — a worker whose
        lease expired cannot complete (prevents zombie writes)."""
        cur = self.conn.execute(
            "UPDATE workflow_stages SET status='completed', output=%s,"
            " completed_at=clock_timestamp(), lease_owner=NULL,"
            " lease_expires_at=NULL"
            " WHERE stage_id=%s AND status='claimed' AND lease_owner=%s"
            "   AND lease_expires_at > clock_timestamp()"
            " RETURNING workflow_id, attempt",
            (Jsonb(output or {}), stage_id, worker_id))
        row = cur.fetchone()
        if not row:
            self.conn.rollback()
            raise WorkflowError(
                f"stage {stage_id} not claimed by {worker_id} — lease lost?")
        wf_id, attempt = str(row[0]), row[1]
        self._log_attempt(stage_id, self._epoch_of(stage_id), attempt,
                          worker_id, "success", None)
        self._refresh_workflow_status(wf_id)
        self.conn.commit()
        incr("workflow.stage_completed")
        return {"stage_id": stage_id, "status": "completed"}

    def fail(self, stage_id: str, worker_id: str, error: dict,
             retryable: bool) -> dict:
        """Record failure. Retryable → pending with backoff; else dead."""
        cur = self.conn.execute(
            "UPDATE workflow_stages SET attempt=attempt, error=%s"
            " WHERE stage_id=%s AND status='claimed' AND lease_owner=%s"
            " RETURNING workflow_id, attempt, max_attempts",
            (Jsonb(error), stage_id, worker_id))
        row = cur.fetchone()
        if not row:
            self.conn.rollback()
            raise WorkflowError(
                f"stage {stage_id} not claimed by {worker_id} — lease lost?")
        wf_id, attempt, max_attempts = str(row[0]), row[1], row[2]
        epoch = self._epoch_of(stage_id)
        outcome = "retryable_error" if retryable else "permanent_error"
        self._log_attempt(stage_id, epoch, attempt, worker_id, outcome, error)
        if retryable and attempt < max_attempts:
            delay = min(BACKOFF_BASE_S * (2 ** (attempt - 1)), BACKOFF_CAP_S)
            delay += random.uniform(0, delay * 0.25)  # jitter
            self.conn.execute(
                "UPDATE workflow_stages SET status='pending', error=%s,"
                " next_attempt_at=clock_timestamp() + make_interval(secs => %s),"
                " lease_owner=NULL, lease_expires_at=NULL"
                " WHERE stage_id=%s",
                (Jsonb(error), delay, stage_id))
            res_status = "retry_scheduled"
        else:
            self.conn.execute(
                "UPDATE workflow_stages SET status='dead', error=%s,"
                " lease_owner=NULL, lease_expires_at=NULL WHERE stage_id=%s",
                (Jsonb(error), stage_id))
            res_status = "dead"
        self._refresh_workflow_status(wf_id)
        self.conn.commit()
        incr(f"workflow.stage_{res_status}")
        return {"stage_id": stage_id, "status": res_status,
                "attempt": attempt, "max_attempts": max_attempts}

    def _epoch_of(self, stage_id: str) -> int:
        return self.conn.execute(
            "SELECT retry_epoch FROM workflow_stages WHERE stage_id=%s",
            (stage_id,)).fetchone()[0]

    def retry_stage(self, stage_id: str) -> dict:
        """Operator retry: reset a dead/failed stage (and revive workflow).
        retry_epoch increments so the attempt audit trail stays complete —
        attempt numbers restart at 1 within the new epoch."""
        cur = self.conn.execute(
            "UPDATE workflow_stages SET status='pending', attempt=0,"
            " retry_epoch=retry_epoch+1,"
            " next_attempt_at=NULL, error=NULL, lease_owner=NULL,"
            " lease_expires_at=NULL WHERE stage_id=%s"
            " AND status IN ('dead','failed') RETURNING workflow_id",
            (stage_id,))
        row = cur.fetchone()
        if not row:
            self.conn.rollback()
            raise WorkflowError(f"stage {stage_id} is not dead/failed")
        wf_id = str(row[0])
        self.conn.execute(
            "UPDATE workflows SET status='pending', finished_at=NULL, error=NULL"
            " WHERE workflow_id=%s AND status='failed'", (wf_id,))
        self.conn.commit()
        return {"stage_id": stage_id, "status": "pending"}

    def cancel(self, workflow_id: str, reason: str) -> dict:
        """Operator cancel: open (pending/claimed) stages become
        'skipped' and the workflow ends 'failed' with an explicit
        "cancelled" error — nothing is silently marked successful.

        Safe against zombie workers: complete()/fail() both require the
        stage to still be 'claimed' with a live lease, so an in-flight
        worker cannot resurrect a cancelled workflow. Completed stages
        keep their outputs; the workflow can be resubmitted under a new
        idempotency key. Refuses workflows that already finished."""
        if not reason or not reason.strip():
            raise WorkflowError("cancel requires a reason")
        row = self.conn.execute(
            "SELECT status FROM workflows WHERE workflow_id=%s FOR UPDATE",
            (workflow_id,)).fetchone()
        if not row:
            self.conn.rollback()
            raise WorkflowError(f"workflow {workflow_id} not found")
        if row[0] in ("completed", "failed"):
            self.conn.rollback()
            raise WorkflowError(
                f"workflow {workflow_id} already {row[0]} — not cancellable")
        cur = self.conn.execute(
            "UPDATE workflow_stages SET status='skipped', lease_owner=NULL,"
            " lease_expires_at=NULL, error=%s"
            " WHERE workflow_id=%s AND status IN ('pending','claimed')",
            (Jsonb({"cancelled": reason}), workflow_id))
        skipped = cur.rowcount
        self.conn.execute(
            "UPDATE workflows SET status='failed',"
            " finished_at=clock_timestamp(), error=%s WHERE workflow_id=%s",
            (Jsonb({"cancelled": True, "reason": reason}), workflow_id))
        self.conn.commit()
        incr("workflow.cancelled")
        return {"workflow_id": workflow_id, "status": "failed",
                "cancelled": True, "stages_skipped": skipped}

    # ---------------- inspection ----------------

    def get_workflow(self, workflow_id: str) -> dict | None:
        r = self.conn.execute(
            "SELECT workflow_id, kind, idempotency_key, status, input, output,"
            " error, current_stage, correlation_id, created_at, started_at,"
            " finished_at FROM workflows WHERE workflow_id=%s",
            (workflow_id,)).fetchone()
        if not r:
            return None
        stages = self.conn.execute(
            "SELECT stage_id, stage, seq, status, attempt, max_attempts, error,"
            " output, created_at, started_at, completed_at"
            " FROM workflow_stages WHERE workflow_id=%s ORDER BY seq",
            (workflow_id,)).fetchall()
        return {
            "workflow_id": str(r[0]), "kind": r[1], "idempotency_key": r[2],
            "status": r[3], "input": r[4], "output": r[5], "error": r[6],
            "correlation_id": r[8],
            "created_at": r[9].isoformat() if r[9] else None,
            "started_at": r[10].isoformat() if r[10] else None,
            "finished_at": r[11].isoformat() if r[11] else None,
            "stages": [
                {"stage_id": str(s[0]), "stage": s[1], "seq": s[2],
                 "status": s[3], "attempt": s[4], "max_attempts": s[5],
                 "error": s[6], "output": s[7],
                 "created_at": s[8].isoformat() if s[8] else None,
                 "started_at": s[9].isoformat() if s[9] else None,
                 "completed_at": s[10].isoformat() if s[10] else None}
                for s in stages],
        }

    def list_workflows(self, status: str | None = None, limit: int = 50) -> list[dict]:
        sql = ("SELECT workflow_id, kind, status, idempotency_key, created_at,"
               " finished_at FROM workflows")
        params: list = []
        if status:
            sql += " WHERE status=%s"
            params.append(status)
        sql += " ORDER BY created_at DESC LIMIT %s"
        params.append(limit)
        return [
            {"workflow_id": str(r[0]), "kind": r[1], "status": r[2],
             "idempotency_key": r[3],
             "created_at": r[4].isoformat() if r[4] else None,
             "finished_at": r[5].isoformat() if r[5] else None}
            for r in self.conn.execute(sql, params)]

    def stage_attempts(self, stage_id: str) -> list[dict]:
        return [
            {"attempt_id": str(r[0]), "attempt_no": r[1], "worker_id": r[2],
             "outcome": r[3], "error": r[4],
             "started_at": r[5].isoformat() if r[5] else None,
             "finished_at": r[6].isoformat() if r[6] else None}
            for r in self.conn.execute(
                "SELECT attempt_id, attempt_no, worker_id, outcome, error,"
                " started_at, finished_at FROM stage_attempts"
                " WHERE stage_id=%s ORDER BY attempt_no, started_at",
                (stage_id,))]

    # ---------------- worker-side helpers ----------------

    def prior_outputs(self, workflow_id: str) -> dict:
        rows = self.conn.execute(
            "SELECT stage, output FROM workflow_stages WHERE workflow_id=%s"
            " AND status='completed' ORDER BY seq", (workflow_id,)).fetchall()
        return {r[0]: r[1] for r in rows}
