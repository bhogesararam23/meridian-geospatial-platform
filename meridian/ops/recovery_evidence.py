"""Ops recovery evidence gates — config alone is never enough.

PITR and TLS are complete only when a drill/handshake artifact exists
and passes structural checks. This module never invents evidence.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any
from collections.abc import Mapping


REQUIRED_PITR_FIELDS = (
    "drill_id",
    "started_at",
    "restored_at",
    "wal_target",
    "outcome",
)

REQUIRED_TLS_FIELDS = (
    "endpoint",
    "probed_at",
    "protocol",
    "outcome",
)

REQUIRED_ARTIFACT_INTEGRITY_FIELDS = (
    "probed_at",
    "store_root",
    "sample_limit",
    "sample_ok",
    "outcome",
)


def _load_mapping(path: Path) -> Mapping[str, Any] | None:
    if not path.is_file():
        return None
    text = path.read_text(encoding="utf-8")
    try:
        import json
        data = json.loads(text)
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, Mapping) else None


def evaluate_pitr_evidence(path: str | Path | None) -> dict:
    """Judge a PITR drill evidence file.

    ``outcome`` must be ``passed`` for complete=True. Missing file or
    fields ⇒ incomplete (never assumed passed).
    """
    if path is None:
        return {
            "complete": False,
            "reason": "no evidence path",
            "required_fields": list(REQUIRED_PITR_FIELDS),
        }
    p = Path(path)
    data = _load_mapping(p)
    if data is None:
        return {
            "complete": False,
            "reason": "missing or invalid evidence file",
            "path": str(p),
            "required_fields": list(REQUIRED_PITR_FIELDS),
        }
    missing = [f for f in REQUIRED_PITR_FIELDS if f not in data or data.get(f) in (None, "")]
    outcome = str(data.get("outcome") or "")
    complete = not missing and outcome == "passed"
    return {
        "complete": complete,
        "path": str(p),
        "missing_fields": missing,
        "outcome": outcome or None,
        "drill_id": data.get("drill_id"),
        "reason": (
            None if complete else
            ("missing fields: " + ",".join(missing) if missing else
             f"outcome={outcome!r} (need 'passed')")
        ),
        "note": "Config/lockfiles alone ≠ PITR complete",
    }


def evaluate_tls_evidence(path: str | Path | None) -> dict:
    """Judge a TLS handshake probe evidence file."""
    if path is None:
        return {
            "complete": False,
            "reason": "no evidence path",
            "required_fields": list(REQUIRED_TLS_FIELDS),
        }
    p = Path(path)
    data = _load_mapping(p)
    if data is None:
        return {
            "complete": False,
            "reason": "missing or invalid evidence file",
            "path": str(p),
            "required_fields": list(REQUIRED_TLS_FIELDS),
        }
    missing = [f for f in REQUIRED_TLS_FIELDS if f not in data or data.get(f) in (None, "")]
    outcome = str(data.get("outcome") or "")
    complete = not missing and outcome == "passed"
    return {
        "complete": complete,
        "path": str(p),
        "missing_fields": missing,
        "outcome": outcome or None,
        "endpoint": data.get("endpoint"),
        "reason": (
            None if complete else
            ("missing fields: " + ",".join(missing) if missing else
             f"outcome={outcome!r} (need 'passed')")
        ),
        "note": "Config alone ≠ TLS deployment complete",
    }


REQUIRED_SUPPLY_FIELDS = (
    "tool",
    "probed_at",
    "target",
    "outcome",
)


def evaluate_supply_chain_evidence(path: str | Path | None) -> dict:
    """Judge a dependency-audit evidence file.

    Lockfiles alone never suffice. ``outcome`` must be ``passed``.
    """
    if path is None:
        return {
            "complete": False,
            "reason": "no evidence path",
            "required_fields": list(REQUIRED_SUPPLY_FIELDS),
        }
    p = Path(path)
    data = _load_mapping(p)
    if data is None:
        return {
            "complete": False,
            "reason": "missing or invalid evidence file",
            "path": str(p),
            "required_fields": list(REQUIRED_SUPPLY_FIELDS),
        }
    missing = [
        f for f in REQUIRED_SUPPLY_FIELDS
        if f not in data or data.get(f) in (None, "")
    ]
    outcome = str(data.get("outcome") or "")
    complete = not missing and outcome == "passed"
    return {
        "complete": complete,
        "path": str(p),
        "missing_fields": missing,
        "outcome": outcome or None,
        "tool": data.get("tool"),
        "reason": (
            None if complete else
            ("missing fields: " + ",".join(missing) if missing else
             f"outcome={outcome!r} (need 'passed')")
        ),
        "note": "Lockfiles alone ≠ supply-chain audit complete",
    }


def evaluate_artifact_integrity_evidence(path: str | Path | None) -> dict:
    """Judge a CAS integrity-audit evidence file.

    Inventory/config alone never suffice. Requires ``sample_ok`` true and
    ``outcome=passed`` from an executed ``integrity-audit`` / catalogue
    rehash sample — never invents digests.
    """
    if path is None:
        return {
            "complete": False,
            "reason": "no evidence path",
            "required_fields": list(REQUIRED_ARTIFACT_INTEGRITY_FIELDS),
        }
    p = Path(path)
    data = _load_mapping(p)
    if data is None:
        return {
            "complete": False,
            "reason": "missing or invalid evidence file",
            "path": str(p),
            "required_fields": list(REQUIRED_ARTIFACT_INTEGRITY_FIELDS),
        }
    missing = [
        f for f in REQUIRED_ARTIFACT_INTEGRITY_FIELDS
        if f not in data or data.get(f) in (None, "")
    ]
    outcome = str(data.get("outcome") or "")
    sample_ok = data.get("sample_ok") is True
    complete = not missing and outcome == "passed" and sample_ok
    return {
        "complete": complete,
        "path": str(p),
        "missing_fields": missing,
        "outcome": outcome or None,
        "sample_ok": data.get("sample_ok"),
        "sample_limit": data.get("sample_limit"),
        "reason": (
            None if complete else
            ("missing fields: " + ",".join(missing) if missing else
             (f"outcome={outcome!r} (need 'passed')"
              if outcome != "passed" else
              "sample_ok must be true"))
        ),
        "note": (
            "CAS inventory alone ≠ integrity audit complete; require "
            "executed digest sample / catalogue rehash evidence."
        ),
    }


def evaluate_disaster_recovery_evidence(
        plan: Mapping[str, Any] | None,
        evidence: Mapping[str, Any] | None,
) -> dict:
    """Judge nested DR evidence via ``disaster_recovery.score_disaster_recovery``.

    Plans/evidence must be caller-supplied. ``dr_complete`` stays false —
    owner confirmation is required for live failover claims.
    """
    if plan is None:
        return {
            "complete": False,
            "evidence_complete": False,
            "dr_complete": False,
            "reason": "no DR plan",
            "note": "DR composition alone ≠ disaster recovery complete",
        }
    from .disaster_recovery import score_disaster_recovery
    scored = score_disaster_recovery(plan, evidence or {})
    return {
        "complete": bool(scored.get("evidence_complete")),
        "evidence_complete": bool(scored.get("evidence_complete")),
        "dr_complete": False,
        "missing_sections": list(scored.get("missing_sections") or []),
        "sections": scored.get("sections") or {},
        "reason": (
            None if scored.get("evidence_complete") else
            "missing DR sections: " + ",".join(
                scored.get("missing_sections") or [])
        ),
        "note": (
            "DR evidence score only — dr_complete stays false; owner must "
            "confirm live failover/restore."
        ),
    }


def ops_readiness(
        *,
        pitr_evidence: str | Path | None = None,
        tls_evidence: str | Path | None = None,
        supply_chain_evidence: str | Path | None = None,
        artifact_integrity_evidence: str | Path | None = None,
        require_artifact_integrity: bool = False,
        disaster_recovery_plan: Mapping[str, Any] | None = None,
        disaster_recovery_evidence: Mapping[str, Any] | None = None,
        require_disaster_recovery: bool = False,
) -> dict:
    """Combined ops readiness — gates must pass independently.

    ``artifact_integrity_evidence`` and DR are reported always; they gate
    ``complete`` only when the matching ``require_*`` flag is True so
    existing PITR/TLS/supply drills remain independently usable.
    """
    pitr = evaluate_pitr_evidence(pitr_evidence)
    tls = evaluate_tls_evidence(tls_evidence)
    supply = evaluate_supply_chain_evidence(supply_chain_evidence)
    artifacts = evaluate_artifact_integrity_evidence(artifact_integrity_evidence)
    dr = evaluate_disaster_recovery_evidence(
        disaster_recovery_plan, disaster_recovery_evidence)
    core = (
        pitr.get("complete")
        and tls.get("complete")
        and supply.get("complete")
    )
    complete = bool(core and (
        artifacts.get("complete") if require_artifact_integrity else True
    ) and (
        dr.get("evidence_complete") if require_disaster_recovery else True
    ))
    return {
        "pitr": pitr,
        "tls": tls,
        "supply_chain": supply,
        "artifact_integrity": artifacts,
        "disaster_recovery": dr,
        "require_artifact_integrity": bool(require_artifact_integrity),
        "require_disaster_recovery": bool(require_disaster_recovery),
        "complete": complete,
        "note": (
            "PITR drill, TLS handshake, and dependency-audit evidence with "
            "outcome=passed are required; config/lockfiles are insufficient. "
            "CAS integrity / DR evidence are optional unless the matching "
            "require_* flag is True. DR never sets dr_complete."
        ),
    }
