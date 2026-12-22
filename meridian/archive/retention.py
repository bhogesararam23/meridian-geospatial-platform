"""CAS retention policy for reference-safe garbage collection.

Builds protect-sets and GC parameters without deleting anything.
Never weakens ``gc_unreferenced`` safety: active releases, routing
generations, catalogues, and in-progress workflows stay protected.
"""
from __future__ import annotations

from typing import Any
from collections.abc import Iterable, Mapping, Sequence

from meridian.archive.gc_protect import (
    protect_set_from_catalogue,
    protect_set_from_records,
    sha_from_record,
)


DEFAULT_GRACE_S = 3600.0
DEFAULT_RETENTION_DAYS = 30.0


def policy_defaults() -> dict[str, Any]:
    return {
        "grace_s": DEFAULT_GRACE_S,
        "retention_days": DEFAULT_RETENTION_DAYS,
        "dry_run_default": True,
        "protect_categories": [
            "active_routing",
            "catalogue",
            "explicit_records",
            "in_progress_workflow",
        ],
        "note": (
            "Retention configures GC inputs only — deletion still requires "
            "explicit execute and never removes referenced digests."
        ),
    }


def grace_from_retention_days(days: float | None) -> float:
    """Map retention days to ``min_age_s`` (never below DEFAULT_GRACE_S)."""
    if days is None:
        return DEFAULT_GRACE_S
    try:
        secs = float(days) * 86400.0
    except (TypeError, ValueError):
        return DEFAULT_GRACE_S
    return max(DEFAULT_GRACE_S, secs)


def build_protect_set(
        *,
        records: Iterable[Mapping | None] | None = None,
        catalogue_path: str | None = None,
        extra_shas: Sequence[str] | None = None,
        workflow_locators: Iterable[Mapping | None] | None = None,
) -> dict[str, Any]:
    """Union protect digests from catalogues, locators, and workflows."""
    protect: set[str] = set()
    sources: dict[str, int] = {
        "records": 0,
        "catalogue": 0,
        "extra": 0,
        "workflows": 0,
    }
    if records is not None:
        before = len(protect)
        protect |= protect_set_from_records(records)
        sources["records"] = len(protect) - before
    if catalogue_path:
        before = len(protect)
        protect |= protect_set_from_catalogue(catalogue_path)
        sources["catalogue"] = len(protect) - before
    if extra_shas:
        before = len(protect)
        for s in extra_shas:
            if isinstance(s, str) and len(s) == 64:
                protect.add(s.lower())
        sources["extra"] = len(protect) - before
    if workflow_locators is not None:
        before = len(protect)
        for loc in workflow_locators:
            protect |= sha_from_record(loc if isinstance(loc, Mapping) else None)
        sources["workflows"] = len(protect) - before
    return {
        "ok": True,
        "protect_count": len(protect),
        "protect": sorted(protect),
        "sources": sources,
        "note": (
            "Protect-set for ArchiveStore.gc_unreferenced — mark-and-sweep "
            "still skips any digest still referenced by the ledger."
        ),
    }


def plan_gc(
        *,
        retention_days: float | None = None,
        grace_s: float | None = None,
        records: Iterable[Mapping | None] | None = None,
        catalogue_path: str | None = None,
        extra_shas: Sequence[str] | None = None,
        workflow_locators: Iterable[Mapping | None] | None = None,
        protect_active_routing: bool = True,
) -> dict[str, Any]:
    """Dry-run GC plan parameters (does not touch the store)."""
    defaults = policy_defaults()
    if grace_s is not None:
        min_age = max(DEFAULT_GRACE_S, float(grace_s))
    else:
        min_age = grace_from_retention_days(
            retention_days if retention_days is not None
            else defaults["retention_days"])
    protect_doc = build_protect_set(
        records=records,
        catalogue_path=catalogue_path,
        extra_shas=extra_shas,
        workflow_locators=workflow_locators,
    )
    return {
        "ok": True,
        "dry_run": True,
        "min_age_s": min_age,
        "protect_active_routing": bool(protect_active_routing),
        "protect": protect_doc["protect"],
        "protect_count": protect_doc["protect_count"],
        "protect_sources": protect_doc["sources"],
        "defaults": defaults,
        "execute_allowed": False,
        "note": (
            "Plan only — call ArchiveStore.gc_unreferenced with dry_run=True "
            "first; never delete referenced objects or active tilesets."
        ),
    }


def summarize_plan(plan: Mapping[str, Any]) -> str:
    """Human-readable retention / GC plan summary."""
    lines = [
        "CAS retention / GC plan (dry-run)",
        f"  min_age_s: {plan.get('min_age_s')}",
        f"  protect_count: {plan.get('protect_count')}",
        f"  protect_active_routing: {plan.get('protect_active_routing')}",
        f"  execute_allowed: {plan.get('execute_allowed')}",
    ]
    sources = plan.get("protect_sources") or {}
    if isinstance(sources, Mapping):
        for k, v in sources.items():
            lines.append(f"  protect_from_{k}: {v}")
    note = plan.get("note")
    if note:
        lines.append(f"  note: {note}")
    return "\n".join(lines) + "\n"
