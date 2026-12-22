"""Distributed observability planning (no vendor lock-in).

Plans metric/log/trace checklists for gateway, search, routing, acquire
workers, and tile encode. Does not configure Prometheus/OTel exporters
or invent scrape targets.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence


DEFAULT_SERVICES = (
    "gateway",
    "search",
    "routing",
    "acquire_scheduler",
    "acquire_worker",
    "tile_encode",
    "raster",
    "archive_cas",
)


REQUIRED_SIGNALS = (
    "health_endpoint",
    "request_or_job_latency",
    "error_rate",
    "inflight_or_queue_depth",
    "artifact_or_digest_integrity_sample",
)


def plan_observability(
        *,
        services: Sequence[str] | None = None,
        include_traces: bool = False,
        include_logs: bool = True,
) -> dict:
    """Emit per-service signal checklists."""
    svcs = [str(s).strip() for s in (services or DEFAULT_SERVICES) if str(s).strip()]
    if not svcs:
        raise ValueError("services required")
    rows = []
    for svc in svcs:
        signals = [{"id": sid, "status": "pending", "required": True}
                   for sid in REQUIRED_SIGNALS]
        if include_logs:
            signals.append({
                "id": "structured_logs",
                "status": "pending",
                "required": True,
            })
        if include_traces:
            signals.append({
                "id": "distributed_trace_sample",
                "status": "pending",
                "required": False,
                "note": "Opt-in — no OTel vendor assumed",
            })
        rows.append({
            "service": svc,
            "signals": signals,
            "complete": False,
        })
    return {
        "ok": True,
        "service_count": len(rows),
        "services": rows,
        "include_traces": bool(include_traces),
        "include_logs": bool(include_logs),
        "complete": False,
        "note": (
            "Observability plan only — wire exporters with live evidence; "
            "config presence alone is not complete."
        ),
    }


def score_observability(plan: Mapping, evidence: Mapping) -> dict:
    """Score per-service signal evidence maps.

    ``evidence`` shape: ``{service: {signal_id: true|false}}``.
    """
    ev = dict(evidence or {})
    missing = []
    scored = []
    for svc in plan.get("services") or []:
        name = svc.get("service")
        raw_sev = ev.get(name)
        sev = raw_sev if isinstance(raw_sev, Mapping) else {}
        sig_miss = []
        for sig in svc.get("signals") or []:
            if not sig.get("required"):
                continue
            sid = sig.get("id")
            if sev.get(sid) is not True:
                sig_miss.append(sid)
        complete = len(sig_miss) == 0
        if not complete:
            missing.append(name)
        scored.append({
            "service": name,
            "complete": complete,
            "missing_signals": sig_miss,
        })
    return {
        "ok": len(missing) == 0 and bool(scored),
        "complete": len(missing) == 0 and bool(scored),
        "missing_services": missing,
        "services": scored,
        "note": (
            "Evidence score only — does not scrape metrics or claim SLO "
            "compliance."
        ),
    }
