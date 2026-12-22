"""Durable acquire job ticket protocol (Python ↔ Go workers).

Defines the JSON contract for scheduled work without requiring Kafka,
NATS, or gRPC. Tickets live as files or HTTP payloads; authorization
remains Python-side. Dead-letter and retry budget are explicit fields —
workers must not invent infinite retries.
"""
from __future__ import annotations

import json
import time
import uuid
from pathlib import Path
from typing import Any
from collections.abc import Mapping, Sequence


PROTOCOL_VERSION = "meridian-job-v1"
TERMINAL = frozenset({
    "succeeded", "failed", "cancelled", "dead_letter", "skipped",
})
ACTIVE = frozenset({
    "pending", "leased", "running", "retry_wait",
})


def new_ticket(
        *,
        kind: str,
        payload: Mapping[str, Any] | None = None,
        idempotency_key: str | None = None,
        dataset_id: str | None = None,
        max_attempts: int = 3,
        retry_budget_s: float = 3600.0,
        priority: int = 100,
        job_id: str | None = None,
) -> dict:
    """Create a validated pending job ticket."""
    if not kind or not str(kind).strip():
        raise ValueError("kind is required")
    if max_attempts < 1:
        raise ValueError("max_attempts must be >= 1")
    if retry_budget_s <= 0:
        raise ValueError("retry_budget_s must be positive")
    now = time.time()
    jid = job_id or str(uuid.uuid4())
    idem = idempotency_key or jid
    return {
        "protocol": PROTOCOL_VERSION,
        "job_id": jid,
        "kind": str(kind),
        "status": "pending",
        "payload": dict(payload or {}),
        "idempotency_key": str(idem),
        "dataset_id": dataset_id,
        "priority": int(priority),
        "attempt": 0,
        "max_attempts": int(max_attempts),
        "retry_budget_s": float(retry_budget_s),
        "created_at": now,
        "updated_at": now,
        "lease_owner": None,
        "lease_expires_at": None,
        "last_error": None,
        "cancel_requested": False,
        "artifact_refs": [],
        "note": (
            "File/HTTP ticket only — Python authorizes datasets; "
            "workers must honour cancel_requested and retry budgets."
        ),
    }


def validate_ticket(doc: Mapping[str, Any]) -> dict:
    """Validate ticket shape; returns ``{ok, errors, ticket}``."""
    errors: list[str] = []
    if not isinstance(doc, Mapping):
        return {"ok": False, "errors": ["ticket must be an object"], "ticket": None}
    for req in ("protocol", "job_id", "kind", "status", "idempotency_key"):
        if req not in doc or doc.get(req) in (None, ""):
            errors.append(f"missing {req}")
    if doc.get("protocol") not in (None, PROTOCOL_VERSION):
        # Allow missing caught above; wrong version is hard error.
        if doc.get("protocol") != PROTOCOL_VERSION:
            errors.append(f"unsupported protocol {doc.get('protocol')!r}")
    status = doc.get("status")
    if status is not None and status not in TERMINAL | ACTIVE:
        errors.append(f"unknown status {status!r}")
    try:
        attempt = int(doc.get("attempt", 0))
        max_a = int(doc.get("max_attempts", 1))
        if attempt < 0 or max_a < 1:
            errors.append("attempt/max_attempts out of range")
    except (TypeError, ValueError):
        errors.append("attempt/max_attempts must be ints")
    return {
        "ok": not errors,
        "errors": errors,
        "ticket": dict(doc) if not errors else None,
    }


def mark_leased(ticket: Mapping[str, Any], owner: str, *, ttl_s: float = 300.0) -> dict:
    t = dict(ticket)
    if t.get("cancel_requested"):
        t["status"] = "cancelled"
        t["updated_at"] = time.time()
        return t
    if t.get("status") in TERMINAL:
        return t
    now = time.time()
    t["status"] = "leased"
    t["lease_owner"] = str(owner)
    t["lease_expires_at"] = now + float(ttl_s)
    t["updated_at"] = now
    return t


def mark_running(ticket: Mapping[str, Any]) -> dict:
    t = dict(ticket)
    if t.get("cancel_requested"):
        t["status"] = "cancelled"
        t["updated_at"] = time.time()
        return t
    t["status"] = "running"
    t["attempt"] = int(t.get("attempt") or 0) + 1
    t["updated_at"] = time.time()
    return t


def mark_succeeded(
        ticket: Mapping[str, Any],
        *,
        artifact_refs: Sequence[str] | None = None,
) -> dict:
    t = dict(ticket)
    t["status"] = "succeeded"
    t["lease_owner"] = None
    t["lease_expires_at"] = None
    t["last_error"] = None
    if artifact_refs:
        refs = list(t.get("artifact_refs") or [])
        refs.extend(str(a) for a in artifact_refs)
        t["artifact_refs"] = refs
    t["updated_at"] = time.time()
    return t


def mark_failed(ticket: Mapping[str, Any], error: str) -> dict:
    """Apply failure with retry budget / dead-letter rules."""
    t = dict(ticket)
    now = time.time()
    t["last_error"] = str(error)[:2000]
    t["updated_at"] = now
    t["lease_owner"] = None
    t["lease_expires_at"] = None
    if t.get("cancel_requested"):
        t["status"] = "cancelled"
        return t
    attempt = int(t.get("attempt") or 0)
    max_a = int(t.get("max_attempts") or 1)
    created = float(t.get("created_at") or now)
    budget = float(t.get("retry_budget_s") or 0)
    if attempt >= max_a or (now - created) > budget:
        t["status"] = "dead_letter"
    else:
        t["status"] = "retry_wait"
    return t


def request_cancel(ticket: Mapping[str, Any]) -> dict:
    t = dict(ticket)
    t["cancel_requested"] = True
    if t.get("status") in ("pending", "retry_wait", "leased"):
        t["status"] = "cancelled"
    t["updated_at"] = time.time()
    return t


def write_ticket(path: str | Path, ticket: Mapping[str, Any]) -> dict:
    """Atomic write of a ticket JSON file."""
    v = validate_ticket(ticket)
    if not v["ok"]:
        return {"ok": False, "errors": v["errors"], "path": str(path)}
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(ticket, sort_keys=True, indent=2) + "\n",
                   encoding="utf-8")
    tmp.replace(path)
    return {"ok": True, "path": str(path), "job_id": ticket.get("job_id")}


def read_ticket(path: str | Path) -> dict:
    path = Path(path)
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        return {"ok": False, "errors": [str(e)], "ticket": None, "path": str(path)}
    v = validate_ticket(doc)
    v["path"] = str(path)
    return v


def append_dead_letter(dlq_path: str | Path, ticket: Mapping[str, Any]) -> dict:
    """Append a dead-lettered ticket as one NDJSON line."""
    if ticket.get("status") != "dead_letter":
        return {
            "ok": False,
            "error": "ticket status is not dead_letter",
            "path": str(dlq_path),
        }
    path = Path(dlq_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(dict(ticket), sort_keys=True) + "\n"
    with path.open("a", encoding="utf-8") as f:
        f.write(line)
    return {"ok": True, "path": str(path), "job_id": ticket.get("job_id")}
