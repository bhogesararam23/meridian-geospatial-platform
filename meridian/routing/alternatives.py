"""Alternative routes by iterative edge penalisation (GEO-0011 M9-H).

Method (penalty method): find the best route; multiply the cost of every
edge on each route found so far by ``penalty`` and search again. A candidate
is ACCEPTED as an alternative only if all hold:

  * its true (unpenalised) cost is within ``max_stretch`` x the best route,
  * it never traverses the same edge twice (no loops/out-and-back),
  * its length-weighted overlap with every already-accepted route is at most
    ``max_share``.

Every route found is penalised, accepted or not, so the search keeps moving
away from the already-seen corridor. Pure function of the graph: the graph is
shared across requests and is never mutated (penalties are per call).

What this does NOT guarantee: local optimality (no "T-test") and no
traffic awareness — alternatives are different road-class-speed estimates,
and the cost model's caveats (unknown directions, estimated speeds) apply.
"""
from __future__ import annotations

DEFAULT_MAX_STRETCH = 1.5
DEFAULT_MAX_SHARE = 0.7
DEFAULT_PENALTY = 1.6
DEFAULT_MAX_ITER = 12


def _edge_lengths(g, path: dict) -> dict[int, float]:
    out: dict[int, float] = {}
    for sg in path["segments"]:
        out[sg["edge_index"]] = out.get(sg["edge_index"], 0.0) + (
            g.edges[sg["edge_index"]]["length_m"] * abs(sg["f1"] - sg["f0"]))
    return out


def shared_fraction(g, cand: dict, other: dict) -> float:
    """Share of `cand`'s length that runs on edges `other` also uses."""
    a = _edge_lengths(g, cand)
    tot = sum(a.values())
    if tot <= 0:
        return 1.0
    b = set(_edge_lengths(g, other))
    return sum(v for e, v in a.items() if e in b) / tot


def _repeats_edge(path: dict) -> bool:
    seen = set()
    for sg in path["segments"]:
        # the start/goal partial edge may legitimately be one segment; a
        # second visit of any edge (either direction) is a loop
        if sg["edge_index"] in seen:
            return True
        seen.add(sg["edge_index"])
    return False


def find_alternatives(g, start: dict, goal: dict, n: int, *,
                      max_stretch: float = DEFAULT_MAX_STRETCH,
                      max_share: float = DEFAULT_MAX_SHARE,
                      penalty: float = DEFAULT_PENALTY,
                      max_iter: int = DEFAULT_MAX_ITER,
                      max_expand: int = 400_000) -> dict:
    """Return {"best": path|None, "best_cost", "alternatives": [...],
    "searches": int}. Each alternative: {"path","cost","stretch",
    "shared_fraction"}. `best` is None / carries "error" like g.route."""
    best = g.route(start, goal, max_expand=max_expand)
    out = {"best": best, "best_cost": None, "alternatives": [], "searches": 1}
    if best is None or "error" in best or n <= 0:
        return out
    best_cost = g.path_cost(best)
    out["best_cost"] = best_cost
    if best_cost <= 0:
        return out
    accepted = [best]
    pen: dict[int, float] = {}
    last = best
    for _ in range(max_iter):
        for sg in last["segments"]:
            pen[sg["edge_index"]] = pen.get(sg["edge_index"], 1.0) * penalty
        cand = g.route(start, goal, max_expand=max_expand, edge_penalty=pen)
        out["searches"] += 1
        if cand is None or "error" in cand:
            break
        last = cand
        cost = g.path_cost(cand)
        if cost > best_cost * max_stretch or _repeats_edge(cand):
            continue
        share = max(shared_fraction(g, cand, p) for p in accepted)
        if share > max_share:
            continue
        accepted.append(cand)
        out["alternatives"].append({"path": cand, "cost": cost,
                                    "stretch": cost / best_cost,
                                    "shared_fraction": share})
        if len(out["alternatives"]) >= n:
            break
    return out
