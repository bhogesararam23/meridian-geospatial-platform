"""Map-match quality summaries (research; no invented GPS accuracy).

Consumes an existing ``map_match`` result dict and reports measurable
statistics. Does not invent sigma, device models, or road-class priors.
"""
from __future__ import annotations

import math
from typing import Any
from collections.abc import Mapping


def _matched_rows(result: Mapping[str, Any]) -> list[dict]:
    # Prefer ``matches`` (list). ``matched`` may be a count (API) or a list
    # (older research fixtures) — never iterate an integer count.
    rows = result.get("matches")
    if not isinstance(rows, list):
        rows = result.get("matched")
    if not isinstance(rows, list):
        rows = []
    out = []
    for r in rows:
        if isinstance(r, Mapping) and r.get("edge_id") is not None:
            out.append(dict(r))
        else:
            out.append({})
    return out


def snap_distances_m(result: Mapping[str, Any]) -> list[float]:
    """Finite snap distances from matched points (skips unmatched)."""
    dists = []
    for r in _matched_rows(result):
        if not r:
            continue
        d = r.get("distance_m")
        if d is None:
            continue
        try:
            v = float(d)
        except (TypeError, ValueError):
            continue
        if math.isfinite(v) and v >= 0:
            dists.append(v)
    return dists


def gap_runs(result: Mapping[str, Any]) -> list[dict]:
    """Contiguous unmatched index runs in the matched sequence."""
    rows = _matched_rows(result)
    runs: list[dict] = []
    i = 0
    n = len(rows)
    while i < n:
        if rows[i]:
            i += 1
            continue
        j = i
        while j < n and not rows[j]:
            j += 1
        runs.append({"start": i, "end": j - 1, "length": j - i})
        i = j
    return runs


def _edge_nodes(row: Mapping[str, Any]) -> tuple[Any, Any] | None:
    a = row.get("from_node", row.get("u"))
    b = row.get("to_node", row.get("v"))
    if a is None or b is None:
        return None
    return a, b


def edge_transition_breaks(result: Mapping[str, Any]) -> list[dict]:
    """Consecutive matched edges that do not share an endpoint node.

    Requires ``from_node``/``to_node`` (or ``u``/``v``) on match rows.
    Skips pairs lacking node fields — does not invent topology.
    """
    rows = _matched_rows(result)
    breaks: list[dict] = []
    prev_idx = None
    prev_nodes = None
    for i, row in enumerate(rows):
        if not row:
            prev_idx = None
            prev_nodes = None
            continue
        nodes = _edge_nodes(row)
        if nodes is None:
            prev_idx = None
            prev_nodes = None
            continue
        if prev_nodes is not None and prev_idx is not None:
            shared = set(prev_nodes) & set(nodes)
            if not shared:
                breaks.append({
                    "from_index": prev_idx,
                    "to_index": i,
                    "from_edge_id": rows[prev_idx].get("edge_id"),
                    "to_edge_id": row.get("edge_id"),
                    "from_nodes": list(prev_nodes),
                    "to_nodes": list(nodes),
                })
        prev_idx = i
        prev_nodes = nodes
    return breaks


def _row_point_lonlat(row: Mapping[str, Any]) -> tuple[float, float] | None:
    """Extract lon/lat from a match row ``point`` when present."""
    pt = row.get("point")
    if isinstance(pt, (list, tuple)) and len(pt) >= 2:
        try:
            lon, lat = float(pt[0]), float(pt[1])
        except (TypeError, ValueError):
            return None
        if math.isfinite(lon) and math.isfinite(lat):
            return lon, lat
    if isinstance(pt, Mapping):
        try:
            lon = float(pt.get("lon", pt.get("x")))
            lat = float(pt.get("lat", pt.get("y")))
        except (TypeError, ValueError):
            return None
        if math.isfinite(lon) and math.isfinite(lat):
            return lon, lat
    return None


def _haversine_m(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    """Great-circle metres (WGS84 mean radius)."""
    r = 6371008.8
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = (math.sin(dphi / 2) ** 2
         + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2)
    return 2 * r * math.asin(min(1.0, math.sqrt(a)))


def snap_path_jumps(
        result: Mapping[str, Any],
        *,
        threshold_m: float = 500.0,
) -> list[dict]:
    """Consecutive matched snap points farther than ``threshold_m``.

    Uses row ``point`` coordinates only — does not invent GPS accuracy.
    Skips pairs lacking points. Threshold is a QC hint, not a ground truth.
    """
    if not (threshold_m > 0) or not math.isfinite(threshold_m):
        raise ValueError("threshold_m must be a positive finite number")
    rows = _matched_rows(result)
    jumps: list[dict] = []
    prev_idx = None
    prev_ll = None
    for i, row in enumerate(rows):
        if not row:
            prev_idx = None
            prev_ll = None
            continue
        ll = _row_point_lonlat(row)
        if ll is None:
            prev_idx = None
            prev_ll = None
            continue
        if prev_ll is not None and prev_idx is not None:
            d = _haversine_m(prev_ll[0], prev_ll[1], ll[0], ll[1])
            if d > threshold_m:
                jumps.append({
                    "from_index": prev_idx,
                    "to_index": i,
                    "distance_m": round(d, 3),
                    "from_edge_id": rows[prev_idx].get("edge_id"),
                    "to_edge_id": row.get("edge_id"),
                })
        prev_idx = i
        prev_ll = ll
    return jumps


def summarize_map_match(result: Mapping[str, Any]) -> dict:
    """Aggregate QC metrics over a map_match response."""
    rows = _matched_rows(result)
    n = len(rows)
    matched_n = sum(1 for r in rows if r)
    dists = snap_distances_m(result)
    gaps = gap_runs(result)
    breaks = edge_transition_breaks(result)
    jumps = snap_path_jumps(result)
    median = None
    p95 = None
    if dists:
        s = sorted(dists)
        mid = len(s) // 2
        median = s[mid] if len(s) % 2 else 0.5 * (s[mid - 1] + s[mid])
        p95 = s[min(len(s) - 1, int(math.ceil(0.95 * len(s)) - 1))]
    return {
        "point_count": n,
        "matched_count": matched_n,
        "unmatched_count": n - matched_n,
        "match_fraction": (matched_n / n) if n else 0.0,
        "method": result.get("method"),
        "quality_label": result.get("quality"),
        "snap_distance_m": {
            "count": len(dists),
            "median": median,
            "p95": p95,
            "max": max(dists) if dists else None,
            "mean": (sum(dists) / len(dists)) if dists else None,
        },
        "gap_runs": gaps,
        "gap_run_count": len(gaps),
        "longest_gap": max((g["length"] for g in gaps), default=0),
        "edge_transition_breaks": breaks,
        "edge_transition_break_count": len(breaks),
        "snap_path_jumps": jumps,
        "snap_path_jump_count": len(jumps),
        "note": (
            "Statistics describe the matcher output only — they are not "
            "GPS accuracy or ground-truth correctness"
        ),
    }


def compare_methods(
        greedy: Mapping[str, Any],
        hmm: Mapping[str, Any],
) -> dict:
    """Compare two map_match summaries (e.g. greedy vs viterbi)."""
    a = summarize_map_match(greedy)
    b = summarize_map_match(hmm)
    return {
        "greedy": a,
        "hmm": b,
        "matched_delta": b["matched_count"] - a["matched_count"],
        "median_snap_delta_m": (
            None
            if a["snap_distance_m"]["median"] is None
            or b["snap_distance_m"]["median"] is None
            else b["snap_distance_m"]["median"] - a["snap_distance_m"]["median"]
        ),
    }
