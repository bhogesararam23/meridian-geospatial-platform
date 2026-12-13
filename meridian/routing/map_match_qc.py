"""Map-match quality summaries (research; no invented GPS accuracy).

Consumes an existing ``map_match`` result dict and reports measurable
statistics. Does not invent sigma, device models, or road-class priors.
"""
from __future__ import annotations

import math
from typing import Any, Mapping, Sequence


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


def summarize_map_match(result: Mapping[str, Any]) -> dict:
    """Aggregate QC metrics over a map_match response."""
    rows = _matched_rows(result)
    n = len(rows)
    matched_n = sum(1 for r in rows if r)
    dists = snap_distances_m(result)
    gaps = gap_runs(result)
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
