"""Content-addressed routing graph artifact lifecycle (MRGBIN01 + mrgpkg).

Stages are explicit so ops can verify progress without inventing a new
binary format. MRGBIN02 is not introduced here.
"""
from __future__ import annotations

from collections.abc import Callable

# Ordered lifecycle stages (publication path).
STAGES = (
    "source_generation",
    "normalization",
    "validation",
    "directionality_verification",
    "turn_restriction_processing",
    "binary_encoding",
    "content_hashing",
    "artifact_publication",
    "manifest_generation",
    "integrity_verification",
    "catalogue_registration",
    "version_management",
    "loading",
    "routing",
    "retirement",
)


def ch_research_status(*,
                       python_parity_ok: bool | None = None,
                       native_parity_ok: bool | None = None,
                       wired_into_router: bool = False) -> dict:
    """Status for toy CH research — never claims production readiness.

    ``wired_into_router`` must stay False until an accepted ADR and DE
    evidence justify opt-in production use.
    """
    return {
        "research_only": True,
        "python_parity_ok": python_parity_ok,
        "native_parity_ok": native_parity_ok,
        "wired_into_router": bool(wired_into_router),
        "format_impact": None,
        "note": (
            "Toy undirected CH with witness search — not CH/CRP production "
            "and not an MRGBIN02 proposal."
        ),
    }


def stage_index(name: str) -> int:
    try:
        return STAGES.index(name)
    except ValueError as e:
        raise KeyError(f"unknown lifecycle stage: {name}") from e


def checklist(*,
              has_package: bool = False,
              has_mrgbin: bool = False,
              has_overlay: bool = False,
              has_mralt: bool = False,
              directionality_summary: dict | None = None,
              structure_ok: bool | None = None,
              published: bool = False,
              verified: bool = False,
              content_rehash_ok: bool | None = None,
              registered: bool = False,
              loaded: bool = False,
              retired: bool = False) -> dict:
    """Build a lifecycle status map from known facts (no I/O).

    ``has_overlay`` marks an ADR-0018 MRGOVL01 border overlay as present
    for catalogue/GC protect; ``has_mralt`` marks an MRALT01 landmark
    sidecar. Does not invent MRGBIN02.
    """
    d = directionality_summary or {}
    unknown = int(d.get("unknown") or d.get("count_unknown") or 0)
    total = int(d.get("total") or d.get("edge_count") or 0)
    status = {
        "source_generation": True,  # assumed if caller builds checklist
        "normalization": structure_ok is not False,
        "validation": structure_ok is True if structure_ok is not None else None,
        "directionality_verification": (
            None if not directionality_summary else {
                "ok": True,
                "all_unknown": total > 0 and unknown == total,
                "unknown": unknown,
                "total": total,
            }
        ),
        "turn_restriction_processing": None,  # optional
        "binary_encoding": has_mrgbin or has_mralt,
        "content_hashing": (
            has_mrgbin or has_package or has_overlay or has_mralt
        ),
        "artifact_publication": published or has_overlay or has_mralt,
        "manifest_generation": (
            published or registered or has_overlay or has_mralt
        ),
        "integrity_verification": (
            {
                "ok": bool(verified) and (
                    content_rehash_ok is not False),
                "digest_ok": bool(verified),
                "content_rehash_ok": content_rehash_ok,
            }
            if content_rehash_ok is not None
            else verified
        ),
        "catalogue_registration": registered,
        "version_management": registered or retired,
        "loading": loaded,
        "routing": loaded and not retired,
        "retirement": retired,
        "format": (
            "MRGBIN01" if has_mrgbin else
            ("mrgpkg" if has_package else
             ("MRGOVL01" if has_overlay else
              ("MRALT01" if has_mralt else None)))
        ),
        "has_overlay": has_overlay,
        "has_mralt": has_mralt,
        "mrgbin02": False,
    }
    # Gate: do not claim directionality complete when all unknown
    if isinstance(status["directionality_verification"], dict):
        if status["directionality_verification"]["all_unknown"]:
            status["directionality_verification"]["note"] = (
                "all edges unknown — exploratory both-ways; not verified two-way"
            )
    return status


def advance_ready(status: dict, target: str) -> bool:
    """True if prerequisite stages before ``target`` are not False."""
    idx = stage_index(target)
    for name in STAGES[:idx]:
        v = status.get(name)
        if v is False:
            return False
        if isinstance(v, dict) and v.get("ok") is False:
            return False
    return True


def gc_protect_plan(
        *,
        package_sha256: str | None = None,
        mrgbin_sha256: str | None = None,
        overlay_sha256: str | None = None,
        mralt_sha256: str | None = None,
        catalogue_path: str | None = None,
        retention_days: float | None = 30.0,
) -> dict:
    """Dry-run CAS retention plan protecting routing artifact digests.

    Does not delete anything. Wraps ``archive.retention.plan_gc``.
    """
    from meridian.archive.retention import plan_gc

    records = []
    for sha, kind in (
        (package_sha256, "mrgpkg"),
        (mrgbin_sha256, "mrgbin"),
        (overlay_sha256, "mrgovl"),
        (mralt_sha256, "mralt"),
    ):
        if isinstance(sha, str) and len(sha) == 64:
            records.append({"kind": kind, "sha256": sha})
    plan = plan_gc(
        retention_days=retention_days,
        records=records or None,
        catalogue_path=catalogue_path,
        protect_active_routing=True,
    )
    plan["lifecycle"] = "gc_protect_before_retirement"
    plan["note"] = (
        (plan.get("note") or "")
        + " Routing digests protected for mark-and-sweep; never delete "
        "active generations or in-progress publishes."
    )
    return plan


def run_hooks(hooks: dict[str, Callable[[], dict]], *, stop_on_fail: bool = True) -> dict:
    """Execute optional stage hooks in order; collect reports."""
    reports = {}
    for name in STAGES:
        fn = hooks.get(name)
        if fn is None:
            continue
        rep = fn()
        reports[name] = rep
        if stop_on_fail and isinstance(rep, dict) and rep.get("ok") is False:
            break
    return {"ok": all(
        (r.get("ok") is not False) for r in reports.values() if isinstance(r, dict)
    ), "reports": reports}
