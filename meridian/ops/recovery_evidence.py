"""Ops recovery evidence gates — config alone is never enough.

PITR and TLS are complete only when a drill/handshake artifact exists
and passes structural checks. This module never invents evidence.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping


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


def ops_readiness(
        *,
        pitr_evidence: str | Path | None = None,
        tls_evidence: str | Path | None = None,
        supply_chain_evidence: str | Path | None = None,
) -> dict:
    """Combined ops readiness — gates must pass independently."""
    pitr = evaluate_pitr_evidence(pitr_evidence)
    tls = evaluate_tls_evidence(tls_evidence)
    supply = evaluate_supply_chain_evidence(supply_chain_evidence)
    return {
        "pitr": pitr,
        "tls": tls,
        "supply_chain": supply,
        "complete": bool(
            pitr.get("complete")
            and tls.get("complete")
            and supply.get("complete")
        ),
        "note": (
            "PITR drill, TLS handshake, and dependency-audit evidence with "
            "outcome=passed are required; config/lockfiles are insufficient."
        ),
    }
