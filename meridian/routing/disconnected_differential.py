"""Differential checks for disconnected / sparse road networks (research).

Compares expected unreachability against routed results without inventing
edges or claiming full-network coverage.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence


def classify_route_result(doc: Mapping | None) -> dict:
    """Classify a gateway/offline route dict for connectivity tests."""
    if not isinstance(doc, Mapping):
        return {
            "reachable": False,
            "error": "missing_result",
            "cost": None,
        }
    err = doc.get("error")
    if err or doc.get("ok") is False:
        return {
            "reachable": False,
            "error": str(err or "ok_false"),
            "cost": None,
        }
    cost = None
    for key in ("cost", "best_cost", "duration_s", "distance_m"):
        if doc.get(key) is not None:
            try:
                cost = float(doc[key])
                break
            except (TypeError, ValueError):
                cost = None
    return {
        "reachable": cost is not None,
        "error": None,
        "cost": cost,
    }


def compare_expect_unreachable(
        result: Mapping | None,
        *,
        expect_unreachable: bool = True,
) -> dict:
    """Pass when reachability matches the expected disconnected case."""
    cls = classify_route_result(result)
    if expect_unreachable:
        ok = not cls["reachable"]
        mismatch = "unexpected_path" if cls["reachable"] else None
    else:
        ok = bool(cls["reachable"])
        mismatch = "unexpected_unreachability" if not cls["reachable"] else None
    return {
        "ok": ok,
        "expect_unreachable": expect_unreachable,
        "reachable": cls["reachable"],
        "cost": cls["cost"],
        "error": cls["error"],
        "mismatch": mismatch,
        "note": (
            "Disconnected-network differential — does not invent edges; "
            "use for sparse / component-isolation regression samples."
        ),
    }


def classify_long_distance(
        result: Mapping | None,
        *,
        min_distance_m: float = 50_000.0,
) -> dict:
    """Flag whether a route meets a long-distance threshold (research).

    Does not invent paths. Missing/error results are reported as not long.
    """
    cls = classify_route_result(result)
    cost = cls.get("cost")
    long_ok = bool(cls["reachable"] and cost is not None and cost >= float(min_distance_m))
    return {
        "ok": cls["reachable"],
        "reachable": cls["reachable"],
        "cost": cost,
        "min_distance_m": float(min_distance_m),
        "long_distance": long_ok,
        "error": cls.get("error"),
        "note": (
            "Long-distance classifier only — threshold is caller-supplied; "
            "does not invent geometry or claim continental coverage."
        ),
    }


def summarize_batch(rows: Sequence[Mapping]) -> dict:
    """Aggregate ``compare_expect_unreachable`` rows."""
    ok_n = 0
    fail_n = 0
    unexpected_paths = 0
    unexpected_unreach = 0
    for row in rows:
        if not isinstance(row, Mapping):
            fail_n += 1
            continue
        if row.get("ok"):
            ok_n += 1
        else:
            fail_n += 1
            if row.get("mismatch") == "unexpected_path":
                unexpected_paths += 1
            if row.get("mismatch") == "unexpected_unreachability":
                unexpected_unreach += 1
    return {
        "pairs": len(rows),
        "ok_count": ok_n,
        "fail_count": fail_n,
        "unexpected_path_count": unexpected_paths,
        "unexpected_unreachability_count": unexpected_unreach,
        "ok": fail_n == 0,
        "note": (
            "Sparse disconnected-network summary — not a global "
            "connectivity claim."
        ),
    }
