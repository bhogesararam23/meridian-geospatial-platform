"""Routing mode profile inventory (car / bicycle / pedestrian).

Documents costing profile keys without inventing sidewalks, speeds, or
access attributes. Soft modes stay behind soft_mode_gate.
"""
from __future__ import annotations

from typing import Mapping, Sequence


PROFILES = (
    {
        "id": "car",
        "mode": "hard",
        "production_path": True,
        "requires_soft_mode_gate": False,
        "note": "Default motor vehicle costing",
    },
    {
        "id": "bicycle",
        "mode": "soft",
        "production_path": False,
        "requires_soft_mode_gate": True,
        "note": "Soft-mode — rights review + soft_mode_gate required",
    },
    {
        "id": "pedestrian",
        "mode": "soft",
        "production_path": False,
        "requires_soft_mode_gate": True,
        "note": "Soft-mode — rights review + soft_mode_gate required",
    },
)


def inventory_mode_profiles(
        *,
        include_soft: bool = True,
) -> dict:
    rows = []
    for p in PROFILES:
        if not include_soft and p["mode"] == "soft":
            continue
        rows.append(dict(p))
    return {
        "ok": True,
        "profile_count": len(rows),
        "profiles": rows,
        "soft_mode_production_ready": False,
        "note": (
            "Mode inventory only — does not invent sidewalks/cycleways or "
            "set soft_mode production_ready."
        ),
    }


def gate_mode_enablement(
        profile_id: str,
        *,
        soft_mode_gate_complete: bool = False,
        rights_review_complete: bool = False,
) -> dict:
    match = next((p for p in PROFILES if p["id"] == profile_id), None)
    if match is None:
        return {
            "ok": False,
            "profile_id": profile_id,
            "allowed": False,
            "reason": "unknown_profile",
        }
    if not match["requires_soft_mode_gate"]:
        return {
            "ok": True,
            "profile_id": profile_id,
            "allowed": True,
            "production_ready": match["production_path"],
            "note": "Hard mode — still subject to graph_qc / package gates",
        }
    allowed = bool(soft_mode_gate_complete and rights_review_complete)
    return {
        "ok": True,
        "profile_id": profile_id,
        "allowed": allowed,
        "production_ready": False,
        "soft_mode_gate_complete": bool(soft_mode_gate_complete),
        "rights_review_complete": bool(rights_review_complete),
        "reason": (
            None if allowed else
            "soft_mode_gate_complete and rights_review_complete required"
        ),
        "note": (
            "Even when allowed, production_ready stays false — soft_mode_gate "
            "never sets production_ready."
        ),
    }
