"""Streaming extract planning over ZIP central-directory listings.

Filters members without extracting. Prefer Go ``list_zip_members`` (≥0.1.19)
for the listing; this module is pure planning over that JSON.
Does not bypass dataset authorization policy.
"""
from __future__ import annotations

from typing import Any
from collections.abc import Mapping, Sequence


def plan_from_members(
        members: Sequence[Mapping[str, Any]] | None,
        *,
        include_suffixes: Sequence[str] | None = None,
        exclude_suffixes: Sequence[str] | None = None,
        max_uncompressed_bytes: int | None = None,
        skip_dirs: bool = True,
) -> dict:
    """Select ZIP members for sequential extraction.

    ``include_suffixes`` / ``exclude_suffixes`` are case-insensitive
    (e.g. ``.shp``, ``.dbf``). Never extracts; returns a plan only.
    """
    include = tuple(s.lower() for s in (include_suffixes or ()))
    exclude = tuple(s.lower() for s in (exclude_suffixes or ()))
    selected = []
    skipped = []
    total_uncompressed = 0
    for m in members or []:
        if not isinstance(m, Mapping):
            continue
        name = str(m.get("name") or "")
        is_dir = bool(m.get("is_dir"))
        try:
            unc = int(m.get("uncompressed_size") or 0)
        except (TypeError, ValueError):
            unc = 0
        try:
            comp = int(m.get("compressed_size") or 0)
        except (TypeError, ValueError):
            comp = 0
        reason = None
        if skip_dirs and (is_dir or name.endswith("/")):
            reason = "directory"
        elif include and not any(name.lower().endswith(sfx) for sfx in include):
            reason = "include_suffix_miss"
        elif exclude and any(name.lower().endswith(sfx) for sfx in exclude):
            reason = "exclude_suffix"
        elif (
            max_uncompressed_bytes is not None
            and unc > int(max_uncompressed_bytes)
        ):
            reason = "uncompressed_too_large"
        row = {
            "name": name,
            "compressed_size": comp,
            "uncompressed_size": unc,
            "method": m.get("method"),
            "is_dir": is_dir,
        }
        if reason:
            skipped.append({**row, "reason": reason})
        else:
            selected.append(row)
            total_uncompressed += unc
    return {
        "ok": True,
        "selected_count": len(selected),
        "skipped_count": len(skipped),
        "selected": selected,
        "skipped": skipped,
        "selected_uncompressed_bytes": total_uncompressed,
        "note": (
            "Plan only — extraction must remain policy-authorized and "
            "prefer streaming member reads; Go list_zip_members supplies listings."
        ),
    }


def resume_plan(
        plan: Mapping[str, Any] | None,
        completed_names: Sequence[str] | None = None,
) -> dict:
    """Drop already-completed members from a prior ``plan_from_members`` result.

    Idempotent resume helper for interrupted streaming extracts. Does not
    extract or authorize datasets.
    """
    if not isinstance(plan, Mapping):
        return {"ok": False, "error": "plan required", "selected": []}
    done = {str(n) for n in (completed_names or []) if n is not None}
    remaining = []
    already = []
    for row in plan.get("selected") or []:
        if not isinstance(row, Mapping):
            continue
        name = str(row.get("name") or "")
        if name in done:
            already.append(row)
        else:
            remaining.append(row)
    total = 0
    for row in remaining:
        try:
            total += int(row.get("uncompressed_size") or 0)
        except (TypeError, ValueError):
            pass
    return {
        "ok": True,
        "selected_count": len(remaining),
        "selected": remaining,
        "completed_count": len(already),
        "completed": already,
        "selected_uncompressed_bytes": total,
        "prior_selected_count": int(plan.get("selected_count") or 0),
        "note": (
            "Resume plan only — does not extract; pair with policy-authorized "
            "streaming member reads and Go list_zip_members."
        ),
    }


def batch_members(
        plan: Mapping[str, Any] | None,
        *,
        max_members: int = 32,
        max_uncompressed_bytes: int | None = None,
) -> dict:
    """Slice a plan into a bounded first batch for backpressure.

    Does not extract. Subsequent batches use ``resume_plan`` with completed
    names from prior batches.
    """
    if not isinstance(plan, Mapping):
        return {"ok": False, "error": "plan required", "batch": []}
    if max_members < 1:
        return {"ok": False, "error": "max_members must be >= 1", "batch": []}
    batch: list = []
    bytes_sum = 0
    for row in plan.get("selected") or []:
        if not isinstance(row, Mapping):
            continue
        if len(batch) >= max_members:
            break
        try:
            unc = int(row.get("uncompressed_size") or 0)
        except (TypeError, ValueError):
            unc = 0
        if (
            max_uncompressed_bytes is not None
            and batch
            and bytes_sum + unc > int(max_uncompressed_bytes)
        ):
            break
        batch.append(row)
        bytes_sum += unc
    return {
        "ok": True,
        "batch_count": len(batch),
        "batch": batch,
        "batch_uncompressed_bytes": bytes_sum,
        "remaining_after_batch": max(
            0, int(plan.get("selected_count") or 0) - len(batch)),
        "note": (
            "Bounded extract batch for backpressure — not parallel unzip; "
            "authorization remains in Python acquire policy."
        ),
    }
