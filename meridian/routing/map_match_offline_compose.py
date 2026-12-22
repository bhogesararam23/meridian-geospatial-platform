"""Compose map-match publish gate with offline package readiness.

Does not wire HTTP map-match or admit soft-mode packages.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .map_match_publish_gate import gate_map_match_publish
from .offline_package_gate import plan_offline_package_gate, score_offline_package_gate


def compose_map_match_offline(
        *,
        package_id: str,
        bakeoff: Mapping | None = None,
        evidence_refs: Sequence[str] | None = None,
        owner_adr_id: str | None = None,
        regional_trace_corpus: bool = False,
        offline_evidence: Mapping | None = None,
) -> dict:
    """Fold map-match publish + offline package gates for one package."""
    mm = gate_map_match_publish(
        bakeoff=bakeoff,
        evidence_refs=evidence_refs,
        owner_adr_id=owner_adr_id,
        regional_trace_corpus=regional_trace_corpus,
    )
    pkg_plan = plan_offline_package_gate(package_id=package_id)
    pkg_score = score_offline_package_gate(
        pkg_plan,
        offline_evidence or {},
        soft_mode_production_ready=False,
    )
    return {
        "ok": True,
        "package_id": str(package_id),
        "map_match": mm,
        "offline_package": pkg_score,
        "production_wired": False,
        "publishable": False,
        "note": (
            "Map-match + offline compose only — never wires HTTP map-match "
            "or sets production_ready; soft-mode stays non-publishable."
        ),
    }
