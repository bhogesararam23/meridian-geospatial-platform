"""Bounded acquire ticket scheduler (no message bus).

Coordinates co-located workers with file leases, an optional idempotency
file, cooperative cancel/drain, and per-dataset spacing from a rate table.

Does **not** authorize datasets — callers must only enqueue tickets that
Python policy has already admitted. Does not introduce Kafka/NATS/gRPC.
"""
from __future__ import annotations

import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any
from collections.abc import Callable, Mapping, Sequence

from meridian.acquire.leases import FileLeaseManager
from meridian.acquire.rate_policy import DEFAULT_RATE_PER_SEC


TicketFn = Callable[[Mapping[str, Any]], Any]


def _ticket_key(ticket: Mapping[str, Any], index: int) -> str:
    explicit = ticket.get("lease_key") or ticket.get("key")
    if explicit:
        return str(explicit)
    ds = str(ticket.get("dataset_id") or "unknown").strip() or "unknown"
    src = str(
        ticket.get("source_path")
        or ticket.get("url")
        or ticket.get("ticket_id")
        or index
    )
    return f"{ds}:{src}"


def load_idempo(path: str | Path | None) -> dict[str, Any]:
    if path is None:
        return {}
    p = Path(path)
    if not p.is_file():
        return {}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def save_idempo(path: str | Path | None, doc: Mapping[str, Any]) -> None:
    if path is None:
        return
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(dict(doc), sort_keys=True, indent=2) + "\n",
                   encoding="utf-8")
    tmp.replace(p)


def spacing_s_for_dataset(
        dataset_id: str,
        rate_table: Mapping[str, Any] | None,
) -> float:
    """Seconds to wait between starts for a dataset (token spacing)."""
    if not rate_table:
        return 0.0
    datasets = rate_table.get("datasets") or {}
    try:
        rate = float(datasets.get(dataset_id) or rate_table.get("default")
                     or DEFAULT_RATE_PER_SEC)
    except (TypeError, ValueError):
        rate = DEFAULT_RATE_PER_SEC
    if rate <= 0:
        return 0.0
    return 1.0 / rate


class AcquireScheduler:
    """Run admitted tickets under a concurrency bound + leases + drain."""

    def __init__(
            self,
            leases: FileLeaseManager,
            *,
            owner: str,
            max_inflight: int = 2,
            idempo_path: str | Path | None = None,
            rate_table: Mapping[str, Any] | None = None,
            lease_ttl_s: float = 300.0,
            cancel_event: threading.Event | None = None,
    ):
        if max_inflight < 1:
            raise ValueError("max_inflight must be >= 1")
        self.leases = leases
        self.owner = owner
        self.max_inflight = int(max_inflight)
        self.idempo_path = Path(idempo_path) if idempo_path else None
        self.rate_table = dict(rate_table) if rate_table else None
        self.lease_ttl_s = float(lease_ttl_s)
        self.cancel_event = cancel_event or threading.Event()
        self._last_start: dict[str, float] = {}
        self._start_lock = threading.Lock()
        self._idempo_lock = threading.Lock()

    def request_drain(self) -> None:
        """Signal cooperative cancel; in-flight work finishes, queue stops."""
        self.cancel_event.set()

    def _already_done(self, key: str, idempo: Mapping[str, Any]) -> bool:
        done = idempo.get("completed") or {}
        return key in done

    def _mark_done(self, idempo: dict[str, Any], key: str, result: Any) -> None:
        with self._idempo_lock:
            # Reload so concurrent workers do not clobber each other.
            fresh = load_idempo(self.idempo_path)
            completed = dict(fresh.get("completed") or idempo.get("completed") or {})
            completed[key] = {
                "ok": True,
                "finished_at": time.time(),
                "summary": _summarize_result(result),
            }
            fresh["completed"] = completed
            idempo.clear()
            idempo.update(fresh)
            save_idempo(self.idempo_path, fresh)

    def _wait_spacing(self, dataset_id: str) -> float:
        gap = spacing_s_for_dataset(dataset_id, self.rate_table)
        if gap <= 0:
            return 0.0
        with self._start_lock:
            last = self._last_start.get(dataset_id, 0.0)
            now = time.time()
            wait = max(0.0, gap - (now - last))
            if wait > 0:
                time.sleep(wait)
            self._last_start[dataset_id] = time.time()
            return wait

    def plan(self, tickets: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
        """Classify tickets into runnable / skipped_idempo without executing."""
        idempo = load_idempo(self.idempo_path)
        runnable: list[dict[str, Any]] = []
        skipped: list[dict[str, Any]] = []
        for i, ticket in enumerate(tickets):
            key = _ticket_key(ticket, i)
            row = {"index": i, "key": key,
                   "dataset_id": ticket.get("dataset_id")}
            if self._already_done(key, idempo):
                skipped.append({**row, "reason": "idempo"})
            else:
                runnable.append(row)
        return {
            "ok": True,
            "total": len(tickets),
            "runnable": runnable,
            "runnable_count": len(runnable),
            "skipped_idempo": skipped,
            "skipped_idempo_count": len(skipped),
            "max_inflight": self.max_inflight,
            "drain_requested": self.cancel_event.is_set(),
            "note": (
                "Plan only — authorization remains in Python acquire policy; "
                "scheduler never admits datasets itself."
            ),
        }

    def run(
            self,
            tickets: Sequence[Mapping[str, Any]],
            worker_fn: TicketFn,
    ) -> dict[str, Any]:
        """Execute tickets with bounded concurrency and lease heartbeats."""
        plan = self.plan(tickets)
        idempo = load_idempo(self.idempo_path)
        results: list[dict[str, Any]] = []
        started = time.time()
        cancelled = 0

        def _one(index: int, ticket: Mapping[str, Any]) -> dict[str, Any]:
            key = _ticket_key(ticket, index)
            ds = str(ticket.get("dataset_id") or "")
            if self.cancel_event.is_set():
                return {
                    "ok": False,
                    "status": "cancelled",
                    "key": key,
                    "index": index,
                    "dataset_id": ds,
                }
            waited = self._wait_spacing(ds)
            if self.cancel_event.is_set():
                return {
                    "ok": False,
                    "status": "cancelled",
                    "key": key,
                    "index": index,
                    "dataset_id": ds,
                    "spacing_wait_s": waited,
                }

            def _work():
                return worker_fn(ticket)

            hb = self.leases.run_with_heartbeat(
                key, self.owner, _work, ttl_s=self.lease_ttl_s)
            status = hb.get("status")
            if not hb.get("ok") and status == "busy":
                return {
                    "ok": False,
                    "status": "lease_busy",
                    "key": key,
                    "index": index,
                    "dataset_id": ds,
                    "holder": hb.get("holder"),
                    "spacing_wait_s": waited,
                }
            if hb.get("ok") and status == "completed":
                self._mark_done(idempo, key, hb.get("result"))
            return {
                "ok": bool(hb.get("ok")),
                "status": status,
                "key": key,
                "index": index,
                "dataset_id": ds,
                "result": hb.get("result"),
                "error": hb.get("error"),
                "renewals": hb.get("renewals"),
                "elapsed_s": hb.get("elapsed_s"),
                "spacing_wait_s": waited,
            }

        runnable_indices = [r["index"] for r in plan["runnable"]]
        if not runnable_indices:
            return {
                "ok": True,
                "status": "noop",
                "plan": plan,
                "results": [],
                "completed": 0,
                "failed": 0,
                "cancelled": 0,
                "elapsed_s": 0.0,
                "note": _scheduler_note(),
            }

        with ThreadPoolExecutor(max_workers=self.max_inflight) as pool:
            futs = {
                pool.submit(_one, i, tickets[i]): i
                for i in runnable_indices
                if not self.cancel_event.is_set()
            }
            # Tickets not submitted after drain remain cancelled.
            submitted = set(futs.values())
            for i in runnable_indices:
                if i not in submitted:
                    cancelled += 1
                    results.append({
                        "ok": False,
                        "status": "cancelled",
                        "key": _ticket_key(tickets[i], i),
                        "index": i,
                        "dataset_id": tickets[i].get("dataset_id"),
                    })
            for fut in as_completed(futs):
                row = fut.result()
                if row.get("status") == "cancelled":
                    cancelled += 1
                results.append(row)

        results.sort(key=lambda r: int(r.get("index", 0)))
        completed = sum(1 for r in results if r.get("ok") and r.get("status") == "completed")
        failed = sum(
            1 for r in results
            if r.get("status") not in ("completed", "cancelled")
        )
        return {
            "ok": failed == 0 and cancelled == 0,
            "status": "drained" if cancelled else "finished",
            "plan": plan,
            "results": results,
            "completed": completed,
            "failed": failed,
            "cancelled": cancelled,
            "elapsed_s": round(time.time() - started, 3),
            "max_inflight": self.max_inflight,
            "note": _scheduler_note(),
        }


def summarize_run_metrics(run_result: Mapping[str, Any]) -> dict[str, Any]:
    """Machine-readable metrics from an ``AcquireScheduler.run`` result.

    Safe for structured logs / ops dashboards. Does not invent distributed
    counters — single-process file-lease scheduler only.
    """
    results = list(run_result.get("results") or [])
    by_status: dict[str, int] = {}
    by_dataset: dict[str, int] = {}
    renewals = 0
    spacing = 0.0
    for r in results:
        st = str(r.get("status") or "unknown")
        by_status[st] = by_status.get(st, 0) + 1
        ds = str(r.get("dataset_id") or "")
        if ds:
            by_dataset[ds] = by_dataset.get(ds, 0) + 1
        try:
            renewals += int(r.get("renewals") or 0)
        except (TypeError, ValueError):
            pass
        try:
            spacing += float(r.get("spacing_wait_s") or 0.0)
        except (TypeError, ValueError):
            pass
    plan = run_result.get("plan") or {}
    return {
        "ok": bool(run_result.get("ok")),
        "status": run_result.get("status"),
        "completed": int(run_result.get("completed") or 0),
        "failed": int(run_result.get("failed") or 0),
        "cancelled": int(run_result.get("cancelled") or 0),
        "elapsed_s": run_result.get("elapsed_s"),
        "max_inflight": run_result.get("max_inflight") or plan.get("max_inflight"),
        "runnable_count": plan.get("runnable_count"),
        "skipped_idempo_count": plan.get("skipped_idempo_count"),
        "by_status": dict(sorted(by_status.items())),
        "by_dataset": dict(sorted(by_dataset.items())),
        "lease_renewals_total": renewals,
        "spacing_wait_s_total": round(spacing, 6),
        "note": (
            "Single-host scheduler metrics — not a distributed rate counter; "
            "authorization remains in Python acquire policy."
        ),
    }


def _summarize_result(result: Any) -> Any:
    if result is None:
        return None
    if isinstance(result, Mapping):
        out = {}
        for k in ("ok", "sha256", "dataset_id", "path", "error"):
            if k in result:
                out[k] = result[k]
        return out or {"keys": sorted(str(x) for x in result.keys())[:12]}
    return {"type": type(result).__name__}


def _scheduler_note() -> str:
    return (
        "Bounded file-lease scheduler — not a distributed queue; "
        "Python policy remains authoritative for dataset admission."
    )
