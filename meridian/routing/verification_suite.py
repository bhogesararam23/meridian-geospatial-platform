"""Compose routing verification differentials into one report (research).

Aggregates turn, oneway, and disconnected-network differential batches
without inventing geometry, restrictions, or directionality.
"""
from __future__ import annotations

from typing import Mapping, Sequence

from . import disconnected_differential as DD
from . import oneway_differential as OD
from . import turn_differential as TD


def compose(
        *,
        turn_rows: Sequence[Mapping] | None = None,
        oneway_rows: Sequence[Mapping] | None = None,
        disconnected_rows: Sequence[Mapping] | None = None,
) -> dict:
    """Build a combined verification report from optional row batches."""
    sections = {}
    if turn_rows is not None:
        sections["turn"] = TD.summarize_batch(turn_rows)
    if oneway_rows is not None:
        sections["oneway"] = OD.summarize_batch(oneway_rows)
    if disconnected_rows is not None:
        sections["disconnected"] = DD.summarize_batch(disconnected_rows)
    ok = True
    for name, sec in sections.items():
        if name == "disconnected":
            if not sec.get("ok"):
                ok = False
        # turn/oneway summaries report effect counts, not pass/fail ok
    if "disconnected" not in sections and not sections:
        ok = False
    return {
        "ok": ok if sections else False,
        "sections": sections,
        "section_count": len(sections),
        "note": (
            "Composed routing verification differentials — research only; "
            "does not invent turn restrictions, oneway, or edges."
        ),
    }


def empty_plan() -> dict:
    """Describe available differential suites for ops/docs."""
    from .sparse_fixtures import catalogue as sparse_catalogue

    return {
        "suites": [
            {
                "id": "turn",
                "module": "meridian.routing.turn_differential",
                "purpose": "restricted vs unrestricted cost delta",
            },
            {
                "id": "oneway",
                "module": "meridian.routing.oneway_differential",
                "purpose": "exploratory both-ways vs asserted-only",
            },
            {
                "id": "disconnected",
                "module": "meridian.routing.disconnected_differential",
                "purpose": "expected unreachability on sparse components",
            },
            {
                "id": "long_distance",
                "module": "meridian.routing.disconnected_differential",
                "purpose": "classify_long_distance threshold helper",
            },
        ],
        "sparse_fixtures": sparse_catalogue(),
        "note": (
            "Plan only — run offline/online engines on sparse_fixtures "
            "or real packages to produce row batches, then compose()."
        ),
    }
