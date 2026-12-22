"""Traffic integration boundary for routing (research).

Defines the lawful edge between static road graphs and live/historical
traffic feeds. Does not invent speeds or enable traffic in production.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence


REQUIRED_TRAFFIC_FIELDS = (
    "dataset_id",
    "admission_status",
    "licence_domain",
    "update_cadence",
    "coverage_bbox",
)


def validate_traffic_feed(feed: Mapping | None) -> dict:
    """Validate a caller-supplied traffic feed descriptor."""
    if not isinstance(feed, Mapping):
        return {
            "ok": False,
            "ready": False,
            "reason": "feed descriptor required",
        }
    missing = [
        f for f in REQUIRED_TRAFFIC_FIELDS
        if feed.get(f) in (None, "")
    ]
    status = str(feed.get("admission_status") or "")
    domain = str(feed.get("licence_domain") or "")
    ready = (
        not missing
        and status == "admitted"
        and domain not in ("", "evaluation_only", "unknown", "osm")
    )
    return {
        "ok": ready,
        "ready": ready,
        "missing_fields": missing,
        "admission_status": status or None,
        "licence_domain": domain or None,
        "dataset_id": feed.get("dataset_id"),
        "note": (
            "Traffic descriptor validation only — does not ingest feeds or "
            "mutate edge costs; OSM evaluation_only domains refused."
        ),
    }


def plan_traffic_coupling(
        *,
        graph_generation_id: str,
        traffic_feed: Mapping | None,
        modes: Sequence[str] | None = None,
) -> dict:
    """Plan coupling between a static graph and a traffic feed."""
    if not str(graph_generation_id).strip():
        raise ValueError("graph_generation_id required")
    feed_rep = validate_traffic_feed(traffic_feed)
    mode_list = [str(m).strip() for m in (modes or ("historical",)) if str(m).strip()]
    return {
        "ok": bool(feed_rep.get("ready")),
        "graph_generation_id": str(graph_generation_id),
        "feed": feed_rep,
        "modes": mode_list,
        "edge_cost_overrides": None,
        "production_enabled": False,
        "executed": False,
        "note": (
            "Traffic coupling plan only — no edge costs invented; "
            "production_enabled stays false until owner ADR + admitted feed."
        ),
    }
