"""Time-dependent / transit routing research guards.

Does not invent schedules, speeds, or GTFS. Callers must supply an
admitted feed descriptor before any time-expanded graph work.
"""
from __future__ import annotations

from collections.abc import Mapping


class FeedNotAdmitted(ValueError):
    """Raised when time-dependent routing is requested without a lawful feed."""


REQUIRED_FEED_FIELDS = (
    "dataset_id",
    "licence_domain",
    "admission_status",
    "feed_format",
)

# Formats Meridian may eventually expand — still require admission_status.
KNOWN_FEED_FORMATS = frozenset({
    "gtfs",
    "gtfs-realtime",
    "netex",
    "transxchange",
})


def validate_feed_descriptor(feed: Mapping | None) -> dict:
    """Validate a caller-supplied feed descriptor without loading data."""
    if not isinstance(feed, Mapping):
        raise FeedNotAdmitted("feed descriptor required")
    missing = [f for f in REQUIRED_FEED_FIELDS if not feed.get(f)]
    if missing:
        raise FeedNotAdmitted(f"feed missing fields: {', '.join(missing)}")
    status = str(feed.get("admission_status") or "")
    if status != "admitted":
        raise FeedNotAdmitted(
            f"feed admission_status={status!r}; only 'admitted' is usable"
        )
    domain = str(feed.get("licence_domain") or "")
    if domain in ("", "evaluation_only", "unknown"):
        raise FeedNotAdmitted(
            f"licence_domain={domain!r} is not product-admissible"
        )
    fmt = str(feed.get("feed_format") or "").strip().lower()
    if fmt not in KNOWN_FEED_FORMATS:
        raise FeedNotAdmitted(
            f"feed_format={fmt!r} not in known set {sorted(KNOWN_FEED_FORMATS)}"
        )
    return {
        "ok": True,
        "dataset_id": feed["dataset_id"],
        "licence_domain": domain,
        "feed_format": fmt,
        "known_formats": sorted(KNOWN_FEED_FORMATS),
        "note": "Descriptor valid — schedule graph not built here",
    }


def multimodal_coupling_guard(
        road_source: str | None,
        feed: Mapping | None,
) -> dict:
    """Refuse silent road+transit fusion without admitted feed + road source.

    Does not invent transfer edges or walking connectors.
    """
    road = str(road_source or "").strip()
    feed_rep = time_dependent_ready(feed)
    return {
        "ok": bool(road) and bool(feed_rep.get("ready")),
        "road_source": road or None,
        "feed_ready": bool(feed_rep.get("ready")),
        "feed": feed_rep,
        "transfers": None,
        "note": (
            "No transfer graph is synthesized here — admit both a road "
            "graph generation and a lawful transit feed before multimodal "
            "coupling research."
        ),
    }


def time_dependent_ready(feed: Mapping | None) -> dict:
    """Report whether time-dependent routing may proceed."""
    try:
        v = validate_feed_descriptor(feed)
        return {
            "ready": True,
            "feed": v,
            "note": "Ready for research graph expansion with admitted feed",
        }
    except FeedNotAdmitted as exc:
        return {
            "ready": False,
            "error": str(exc),
            "note": (
                "Do not invent GTFS/schedules. Admit a lawful feed first. "
                "OSM/transit tags alone are not admission."
            ),
        }


def refuse_without_feed(feed: Mapping | None) -> None:
    """Hard guard for call sites that must not silently degrade."""
    validate_feed_descriptor(feed)
