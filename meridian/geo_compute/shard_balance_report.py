"""Spatial shard balance reporting for partitioned compute (offline).

Summarizes caller-supplied shard plans without replacing XYZ with H3/S2
or materializing planet lists.
"""
from __future__ import annotations

from collections.abc import Mapping

from .spatial_shard import summarize_shard_balance


def report_shard_balance(
        *,
        plan: Mapping,
) -> dict:
    """Report balance metrics for a ``plan_spatial_shards`` result."""
    summary = summarize_shard_balance(plan)
    return {
        "ok": True,
        "summary": summary,
        "h3_replaced_xyz": False,
        "planet_materialized": False,
        "note": (
            "Shard balance report only — XYZ retained; never materializes "
            "a planet tile list in one process."
        ),
    }
