"""Acquire scheduler backpressure planning (no message bus).

Defers ticket admission when observed inflight / queue depth exceeds
caller-supplied budgets. Does not authorize datasets or invent load.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence


def plan_backpressure(
        *,
        pending_count: int,
        inflight_count: int,
        max_pending: int = 1_000,
        max_inflight: int = 32,
        high_water_pending: int | None = None,
        high_water_inflight: int | None = None,
) -> dict:
    """Decide whether the scheduler should admit, shed, or pause."""
    if pending_count < 0 or inflight_count < 0:
        raise ValueError("counts must be >= 0")
    if max_pending < 1 or max_inflight < 1:
        raise ValueError("max_pending/max_inflight must be >= 1")
    hw_p = int(high_water_pending) if high_water_pending is not None else max(
        1, int(max_pending * 0.8))
    hw_i = int(high_water_inflight) if high_water_inflight is not None else max(
        1, int(max_inflight * 0.8))
    reasons = []
    if pending_count >= max_pending:
        reasons.append("pending_hard_cap")
    elif pending_count >= hw_p:
        reasons.append("pending_high_water")
    if inflight_count >= max_inflight:
        reasons.append("inflight_hard_cap")
    elif inflight_count >= hw_i:
        reasons.append("inflight_high_water")
    if "pending_hard_cap" in reasons or "inflight_hard_cap" in reasons:
        action = "pause_admit"
    elif reasons:
        action = "shed_low_priority"
    else:
        action = "admit"
    return {
        "ok": True,
        "action": action,
        "reasons": reasons,
        "pending_count": int(pending_count),
        "inflight_count": int(inflight_count),
        "max_pending": int(max_pending),
        "max_inflight": int(max_inflight),
        "high_water_pending": hw_p,
        "high_water_inflight": hw_i,
        "executed": False,
        "note": (
            "Backpressure plan only — does not drop tickets or bypass "
            "Python dataset authorization; no Kafka/NATS/gRPC required."
        ),
    }


def filter_tickets_for_backpressure(
        tickets: Sequence[Mapping],
        plan: Mapping,
        *,
        priority_key: str = "priority",
        keep_highest: bool = True,
) -> dict:
    """When shedding, keep higher-priority tickets (lower numeric priority)."""
    action = str(plan.get("action") or "admit")
    rows = [dict(t) for t in tickets if isinstance(t, Mapping)]
    if action == "admit":
        return {
            "ok": True,
            "action": action,
            "admit": rows,
            "admit_count": len(rows),
            "defer": [],
            "defer_count": 0,
            "executed": False,
        }
    if action == "pause_admit":
        return {
            "ok": True,
            "action": action,
            "admit": [],
            "admit_count": 0,
            "defer": rows,
            "defer_count": len(rows),
            "executed": False,
        }
    # shed_low_priority: keep half (ceil) of highest priority
    def _prio(t: Mapping) -> int:
        try:
            return int(t.get(priority_key, 100))
        except (TypeError, ValueError):
            return 100

    # Lower numeric priority = higher importance when keep_highest.
    ordered = sorted(rows, key=_prio, reverse=not keep_highest)
    keep_n = max(1, (len(ordered) + 1) // 2) if ordered else 0
    admit = ordered[:keep_n]
    defer = ordered[keep_n:]
    return {
        "ok": True,
        "action": action,
        "admit": admit,
        "admit_count": len(admit),
        "defer": defer,
        "defer_count": len(defer),
        "executed": False,
        "note": "Shed plan only — does not mutate ticket files.",
    }
