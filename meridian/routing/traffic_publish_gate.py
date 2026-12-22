"""Traffic feed publish gate (descriptor → production boundary).

Composes traffic_boundary validation without enabling live edge costs
or inventing speeds. OSM evaluation_only feeds stay refused.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .traffic_boundary import plan_traffic_coupling, validate_traffic_feed


def gate_traffic_publish(
        *,
        graph_generation_id: str,
        traffic_feed: Mapping | None,
        evidence_refs: Sequence[str] | None = None,
        owner_adr_id: str | None = None,
        modes: Sequence[str] | None = None,
) -> dict:
    """Refuse traffic production enablement without admitted feed + ADR."""
    feed_rep = validate_traffic_feed(traffic_feed)
    coupling = plan_traffic_coupling(
        graph_generation_id=graph_generation_id,
        traffic_feed=traffic_feed,
        modes=modes,
    )
    refs = [str(r) for r in (evidence_refs or []) if str(r).strip()]
    adr = str(owner_adr_id or "").strip() or None
    missing = []
    if not feed_rep.get("ready"):
        missing.append("admitted_traffic_feed")
    if not refs:
        missing.append("evidence_refs")
    if not adr:
        missing.append("owner_adr_id")
    return {
        "ok": True,
        "allowed": len(missing) == 0,
        "missing": missing,
        "feed": feed_rep,
        "coupling": coupling,
        "evidence_refs": refs,
        "owner_adr_id": adr,
        "production_enabled": False,
        "edge_costs_invented": False,
        "note": (
            "Traffic publish gate never sets production_enabled — "
            "no speeds invented; OSM evaluation_only domains refused."
        ),
    }
