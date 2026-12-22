"""Deterministic failure injection for job_protocol / scheduler tests.

Forces selected tickets to fail so retry budgets and DLQ paths can be
exercised without flaky networks. Never bypasses authorization.
"""
from __future__ import annotations

from typing import Any
from collections.abc import Callable, Mapping, MutableMapping, Sequence

from meridian.acquire import job_protocol as JP


TicketFn = Callable[[Mapping[str, Any]], Any]


def wrap_worker(
        worker_fn: TicketFn,
        *,
        fail_job_ids: Sequence[str] | None = None,
        fail_kinds: Sequence[str] | None = None,
        fail_after_attempts: Mapping[str, int] | None = None,
        error_message: str = "injected_failure",
) -> TicketFn:
    """Return a worker that raises/returns failure for matching tickets.

    Matching is by ``job_id`` and/or ``kind``. ``fail_after_attempts`` maps
    job_id → attempt number (1-based) at which failure is injected.
    """
    fail_ids = {str(x) for x in (fail_job_ids or [])}
    fail_ks = {str(x) for x in (fail_kinds or [])}
    after = {str(k): int(v) for k, v in (fail_after_attempts or {}).items()}

    def _wrapped(ticket: Mapping[str, Any]) -> Any:
        jid = str(ticket.get("job_id") or "")
        kind = str(ticket.get("kind") or "")
        attempt = int(ticket.get("attempt") or 0) + 1  # about to run
        should = False
        if jid and jid in fail_ids:
            should = True
        if kind and kind in fail_ks:
            should = True
        if jid and jid in after:
            should = attempt >= after[jid]
        if should:
            raise RuntimeError(error_message)
        return worker_fn(ticket)

    return _wrapped


def run_with_retries(
        ticket: MutableMapping[str, Any],
        worker_fn: TicketFn,
        *,
        dlq_path: str | None = None,
) -> dict:
    """Execute one job ticket honouring max_attempts / retry_budget / DLQ.

    Mutates ``ticket`` through leased→running→succeeded|retry_wait|dead_letter.
    """
    v = JP.validate_ticket(ticket)
    if not v["ok"]:
        return {"ok": False, "errors": v["errors"]}
    t = dict(ticket)
    history = []
    while True:
        if t.get("cancel_requested") or t.get("status") in JP.TERMINAL:
            break
        t = JP.mark_leased(t, "inject-worker", ttl_s=60.0)
        if t.get("status") == "cancelled":
            break
        t = JP.mark_running(t)
        try:
            result = worker_fn(t)
            t = JP.mark_succeeded(t, artifact_refs=(
                list(result.get("artifact_refs") or [])
                if isinstance(result, Mapping) else None
            ))
            history.append({"attempt": t.get("attempt"), "status": "succeeded"})
            break
        except Exception as e:  # noqa: BLE001 — intentional inject surface
            t = JP.mark_failed(t, str(e))
            history.append({
                "attempt": t.get("attempt"),
                "status": t.get("status"),
                "error": str(e)[:500],
            })
            if t.get("status") == "dead_letter":
                if dlq_path:
                    JP.append_dead_letter(dlq_path, t)
                break
            if t.get("status") != "retry_wait":
                break
    ticket.clear()
    ticket.update(t)
    return {
        "ok": t.get("status") == "succeeded",
        "ticket": t,
        "history": history,
        "note": "Failure-injection harness — not production scheduling",
    }
