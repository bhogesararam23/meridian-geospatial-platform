"""Desktop client adoption gate (Tauri / Electron) without scaffolding.

Requires measured benefit evidence before any desktop shell is adopted.
Does not create Tauri/Electron projects.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .platform_strategy import inventory_client_platforms


def gate_desktop_adoption(
        *,
        candidate_id: str,
        measured_benefit: Mapping | None = None,
        evidence_refs: Sequence[str] | None = None,
        product_demand: bool = False,
) -> dict:
    """Gate Tauri/Electron/native_mobile adoption.

    ``measured_benefit`` may include fps_delta, cold_start_ms, rss_mb_delta
    — all caller-supplied; never invented.
    """
    cid = str(candidate_id).strip().lower()
    if cid not in ("tauri", "electron", "native_mobile"):
        return {
            "ok": False,
            "reason": "unsupported_candidate",
            "candidate_id": cid,
            "adopt": False,
            "scaffolded": False,
            "note": "Only tauri|electron|native_mobile are gated here.",
        }
    inv = inventory_client_platforms(include_deferred=True)
    row = None
    for c in inv.get("candidates") or []:
        if c.get("id") == cid:
            row = c
            break
    refs = [str(r) for r in (evidence_refs or []) if str(r).strip()]
    benefit = dict(measured_benefit or {})
    reasons = []
    if row and row.get("status") == "deferred":
        reasons.append("still_deferred")
    if not product_demand:
        reasons.append("no_product_demand")
    if not refs:
        reasons.append("missing_evidence_refs")
    if not benefit:
        reasons.append("missing_measured_benefit")
    # Never auto-adopt
    return {
        "ok": True,
        "candidate_id": cid,
        "candidate": row,
        "adopt": False,
        "scaffolded": False,
        "webgl2_retained": True,
        "product_demand": bool(product_demand),
        "measured_benefit": benefit,
        "evidence_refs": refs,
        "reasons": reasons,
        "benefit_invented": False,
        "note": (
            "Desktop adoption gate — never scaffolds Tauri/Electron; "
            "WebGL2 retained; adopt stays false until owner review with "
            "measured evidence."
        ),
    }
