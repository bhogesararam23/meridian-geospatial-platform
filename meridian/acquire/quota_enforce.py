"""Apply ``ops.quota_plan`` rows to scheduler-shaped ticket batches.

Planning/enforcement helpers only — does not authorize datasets.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from meridian.ops.quota_plan import plan_source_quotas


def filter_tickets_by_quota(
        tickets: Sequence[Mapping],
        *,
        quota_plan: Mapping,
        inflight_by_dataset: Mapping[str, int] | None = None,
) -> dict:
    """Split tickets into accept / defer based on per-source caps.

    ``inflight_by_dataset`` is caller-observed current load.
    """
    inflight = {
        str(k): int(v)
        for k, v in dict(inflight_by_dataset or {}).items()
    }
    caps = {
        str(s.get("dataset_id")): int(s.get("max_inflight") or 1)
        for s in (quota_plan.get("sources") or [])
        if isinstance(s, Mapping) and s.get("dataset_id")
    }
    global_cap = int(quota_plan.get("global_inflight") or 0)
    accepted, deferred = [], []
    accepted_by: dict[str, int] = {}
    global_accepted = 0
    for raw in tickets:
        if not isinstance(raw, Mapping):
            deferred.append({"reason": "not_mapping"})
            continue
        did = str(raw.get("dataset_id") or "").strip() or "_unset"
        jid = str(raw.get("job_id") or "")
        current = inflight.get(did, 0) + accepted_by.get(did, 0)
        cap = caps.get(did)
        row = {
            "job_id": jid or None,
            "dataset_id": did,
        }
        if global_cap and global_accepted >= global_cap:
            deferred.append({**row, "reason": "global_inflight"})
            continue
        if cap is not None and current >= cap:
            deferred.append({**row, "reason": "source_inflight"})
            continue
        accepted.append(row)
        accepted_by[did] = accepted_by.get(did, 0) + 1
        global_accepted += 1
    return {
        "ok": True,
        "accepted": accepted,
        "accepted_count": len(accepted),
        "deferred": deferred,
        "deferred_count": len(deferred),
        "executed": False,
        "note": (
            "Quota filter only — does not start workers or authorize "
            "datasets; pair with plan_source_quotas."
        ),
    }


def plan_and_filter(
        tickets: Sequence[Mapping],
        sources: Sequence[Mapping],
        *,
        global_inflight: int = 8,
        inflight_by_dataset: Mapping[str, int] | None = None,
) -> dict:
    """Compose ``plan_source_quotas`` then ``filter_tickets_by_quota``."""
    quotas = plan_source_quotas(
        sources, global_inflight=global_inflight)
    filtered = filter_tickets_by_quota(
        tickets,
        quota_plan=quotas,
        inflight_by_dataset=inflight_by_dataset,
    )
    return {
        "ok": True,
        "quotas": quotas,
        "filter": filtered,
        "executed": False,
        "note": filtered["note"],
    }
