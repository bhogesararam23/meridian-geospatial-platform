"""Parallel extract planning for acquire zip/tar jobs (research).

Slices member lists across worker slots with per-source concurrency caps.
Does not unzip archives or bypass dataset authorization.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .extract_plan import batch_members
from .quota_enforce import plan_and_filter


def plan_parallel_extract(
        *,
        members: Sequence[str | Mapping],
        dataset_id: str,
        max_workers: int = 4,
        batch_size: int = 64,
        global_inflight: int = 8,
) -> dict:
    """Plan bounded extract batches fan-out across worker slots."""
    if max_workers < 1:
        raise ValueError("max_workers must be >= 1")
    if batch_size < 1:
        raise ValueError("batch_size must be >= 1")
    if not str(dataset_id).strip():
        raise ValueError("dataset_id required")

    selected = []
    for m in members:
        if isinstance(m, Mapping):
            name = str(m.get("name") or m.get("member") or "").strip()
            if name:
                selected.append({
                    "name": name,
                    "uncompressed_size": int(m.get("uncompressed_size") or 0),
                })
        else:
            name = str(m).strip()
            if name:
                selected.append({"name": name, "uncompressed_size": 0})

    sliced = batch_members(
        {"selected": selected, "selected_count": len(selected)},
        max_members=batch_size * max_workers,
    )
    batch = list(sliced.get("batch") or [])

    tickets = []
    for i, row in enumerate(batch):
        tickets.append({
            "job_id": f"extract-{dataset_id}-{i}",
            "dataset_id": str(dataset_id),
            "kind": "extract_member",
            "member": row.get("name"),
        })
    filtered = plan_and_filter(
        tickets,
        sources=[{
            "dataset_id": dataset_id,
            "max_inflight": max_workers,
        }],
        global_inflight=global_inflight,
    )
    accepted = filtered["filter"]["accepted"]
    slots: list[list[dict]] = [[] for _ in range(max_workers)]
    for i, row in enumerate(accepted):
        slots[i % max_workers].append(row)
    return {
        "ok": True,
        "dataset_id": str(dataset_id),
        "member_count": len(batch),
        "accepted_count": len(accepted),
        "deferred_count": filtered["filter"]["deferred_count"],
        "max_workers": int(max_workers),
        "slots": [
            {"worker_slot": i, "jobs": slots[i]} for i in range(max_workers)
        ],
        "executed": False,
        "note": (
            "Parallel extract plan only — does not unzip or authorize "
            "datasets; honour Python acquire policy."
        ),
    }
