"""Storage / CAS recovery planning (evidence-oriented).

Plans verification of content-addressed archives after disk failure.
Does not rewrite blobs or invent digests.
"""
from __future__ import annotations

from typing import Mapping, Sequence


RECOVERY_CHECKS = (
    "catalogue_inventory_available",
    "sample_blob_rehash_ok",
    "protect_set_restored",
    "orphan_report_reviewed",
    "integrity_audit_passed",
    "serving_smoke_after_restore",
)


def plan_storage_recovery(*, archive_root: str, reason: str) -> dict:
    """Emit recovery checklist for an archive root."""
    if not str(archive_root).strip():
        raise ValueError("archive_root required")
    if not str(reason).strip():
        raise ValueError("reason required")
    return {
        "ok": True,
        "archive_root": str(archive_root),
        "reason": str(reason)[:500],
        "checks": [
            {"id": c, "required": True, "status": "pending"}
            for c in RECOVERY_CHECKS
        ],
        "recovered": False,
        "note": (
            "Storage recovery plan only — inventory alone is insufficient; "
            "sample_ok / integrity audit evidence required before recovered=true."
        ),
    }


def score_storage_recovery(plan: Mapping, evidence: Mapping) -> dict:
    """Score recovery checks; never auto-sets recovered=true."""
    checks = plan.get("checks") or []
    ev = dict(evidence or {})
    scored, missing = [], []
    for c in checks:
        if not isinstance(c, Mapping):
            continue
        cid = str(c.get("id") or "")
        has = cid in ev and ev[cid] not in (None, "", False)
        scored.append({"id": cid, "has_evidence": has})
        if c.get("required") and not has:
            missing.append(cid)
    return {
        "ok": len(missing) == 0 and len(scored) > 0,
        "evidence_complete": len(missing) == 0 and len(scored) > 0,
        "recovered": False,
        "missing_evidence": missing,
        "checks": scored,
        "note": (
            "Evidence score only — owner must confirm live restore; "
            "recovered stays false in this helper."
        ),
    }
