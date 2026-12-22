"""Persistent acquire worker loop over a ticket queue file (no message bus).

Reads a JSON list (or JSONL) of **already-admitted** tickets, runs them
through ``AcquireScheduler``, and can resume via an idempotency file.
Does not authorize datasets and does not bypass OSM isolation.
"""
from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any
from collections.abc import Callable, Mapping

from meridian.acquire.leases import FileLeaseManager
from meridian.acquire.scheduler import AcquireScheduler, TicketFn


def load_tickets(path: str | Path) -> list[dict[str, Any]]:
    """Load tickets from a JSON list, ``{tickets:[...]}``, or JSONL file."""
    p = Path(path)
    text = p.read_text(encoding="utf-8").strip()
    if not text:
        return []
    try:
        doc = json.loads(text)
    except json.JSONDecodeError:
        rows = _load_jsonl(text)
    else:
        if isinstance(doc, dict) and "tickets" in doc:
            rows = doc["tickets"]
        elif isinstance(doc, dict):
            rows = [doc]
        elif isinstance(doc, list):
            rows = doc
        else:
            raise ValueError("ticket JSON must be a list or object")
    if not isinstance(rows, list):
        raise ValueError("ticket file must decode to a list")
    out = []
    for r in rows:
        if not isinstance(r, Mapping):
            raise ValueError("each ticket must be a mapping")
        out.append(dict(r))
    return out


def _load_jsonl(text: str) -> list[Any]:
    rows = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        rows.append(json.loads(line))
    return rows


def run_ticket_file(
        tickets_path: str | Path,
        worker_fn: TicketFn,
        *,
        lease_dir: str | Path,
        owner: str,
        idempo_path: str | Path | None = None,
        rate_table: Mapping[str, Any] | None = None,
        max_inflight: int = 2,
        lease_ttl_s: float = 300.0,
        cancel_event: threading.Event | None = None,
        plan_only: bool = False,
) -> dict[str, Any]:
    """Plan or execute tickets from a file under the bounded scheduler."""
    tickets = load_tickets(tickets_path)
    cancel = cancel_event or threading.Event()
    sched = AcquireScheduler(
        FileLeaseManager(lease_dir, default_ttl_s=lease_ttl_s),
        owner=owner,
        max_inflight=max_inflight,
        idempo_path=idempo_path,
        rate_table=rate_table,
        lease_ttl_s=lease_ttl_s,
        cancel_event=cancel,
    )
    if plan_only:
        plan = sched.plan(tickets)
        return {
            "ok": True,
            "status": "planned",
            "ticket_count": len(tickets),
            "plan": plan,
            "note": (
                "Worker loop plan only — tickets must already be policy-admitted; "
                "no network fetch is performed here."
            ),
        }
    rep = sched.run(tickets, worker_fn)
    rep["ticket_count"] = len(tickets)
    rep["tickets_path"] = str(Path(tickets_path))
    return rep


def echo_worker(ticket: Mapping[str, Any]) -> dict[str, Any]:
    """Test/dev worker that records the ticket key without I/O."""
    return {
        "ok": True,
        "dataset_id": ticket.get("dataset_id"),
        "source_path": ticket.get("source_path") or ticket.get("url"),
        "echo": True,
    }


def bind_cancel_on_interrupt(
        cancel_event: threading.Event,
        *,
        install: Callable[..., Any] | None = None,
) -> threading.Event:
    """Best-effort SIGINT → drain. Safe on Windows; no-op if signal fails."""
    import signal

    def _handler(signum, frame):  # noqa: ARG001
        cancel_event.set()

    try:
        signal.signal(signal.SIGINT, _handler)
    except (ValueError, OSError):
        # Not in main thread or unsupported — caller can set cancel manually.
        pass
    if install is not None:
        install(cancel_event)
    return cancel_event
