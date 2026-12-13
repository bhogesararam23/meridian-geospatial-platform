"""Time-dependent / transit routing research guards.

Does not invent schedules, speeds, or GTFS. Callers must supply an
admitted feed descriptor before any time-expanded graph work.
"""
from __future__ import annotations

from typing import Mapping


class FeedNotAdmitted(ValueError):
    """Raised when time-dependent routing is requested without a lawful feed."""


REQUIRED_FEED_FIELDS = (
    "dataset_id",
    "licence_domain",
    "admission_status",
    "feed_format",
)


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
    return {
        "ok": True,
        "dataset_id": feed["dataset_id"],
        "licence_domain": domain,
        "feed_format": feed["feed_format"],
        "note": "Descriptor valid — schedule graph not built here",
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
