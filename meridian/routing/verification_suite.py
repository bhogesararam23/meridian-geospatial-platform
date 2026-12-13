"""Compose routing verification differentials into one report (research).

Aggregates turn, oneway, and disconnected-network differential batches
without inventing geometry, restrictions, or directionality.
"""
from __future__ import annotations

from typing import Mapping, Sequence

from . import disconnected_differential as DD
from . import map_match_qc as MM
from . import oneway_differential as OD
from . import turn_differential as TD


def compose(
        *,
        turn_rows: Sequence[Mapping] | None = None,
        oneway_rows: Sequence[Mapping] | None = None,
        disconnected_rows: Sequence[Mapping] | None = None,
        map_match_results: Sequence[Mapping] | None = None,
) -> dict:
    """Build a combined verification report from optional row batches."""
    sections = {}
    if turn_rows is not None:
        sections["turn"] = TD.summarize_batch(turn_rows)
    if oneway_rows is not None:
        sections["oneway"] = OD.summarize_batch(oneway_rows)
    if disconnected_rows is not None:
        sections["disconnected"] = DD.summarize_batch(disconnected_rows)
    if map_match_results is not None:
        mm_rows = []
        for r in map_match_results:
            if not isinstance(r, Mapping):
                continue
            # Accept raw map_match payloads or pre-summarized QC dicts.
            if "snap_distance_m" in r and "match_fraction" in r:
                mm_rows.append(dict(r))
            else:
                mm_rows.append(MM.summarize_map_match(r))
        jump_total = sum(int(x.get("snap_path_jump_count") or 0) for x in mm_rows)
        break_total = sum(
            int(x.get("edge_transition_break_count") or 0) for x in mm_rows)
        sections["map_match"] = {
            "ok": True,
            "result_count": len(mm_rows),
            "snap_path_jump_total": jump_total,
            "edge_transition_break_total": break_total,
            "summaries": mm_rows,
            "note": (
                "Map-match QC aggregate — not GPS ground truth; "
                "jumps/breaks are matcher-output heuristics."
            ),
        }
    ok = True
    for name, sec in sections.items():
        if name == "disconnected":
            if not sec.get("ok"):
                ok = False
        # turn/oneway/map_match summaries report effect counts, not pass/fail ok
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
            {
                "id": "map_match",
                "module": "meridian.routing.map_match_qc",
                "purpose": "snap gaps, path jumps, edge-transition breaks",
            },
        ],
        "sparse_fixtures": sparse_catalogue(),
        "note": (
            "Plan only — run offline/online engines on sparse_fixtures "
            "or real packages to produce row batches, then compose()."
        ),
    }
