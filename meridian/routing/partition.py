"""Geographic graph partitioning helpers (research; no fake global coverage).

Splits nodes by lon/lat midlines into quadrant (or custom) cells and
reports border edges. Includes a measured same-OD full vs stitched
border-overlay protocol. Does not invent directionality or write packages.
"""
from __future__ import annotations

from heapq import heappop, heappush
from collections.abc import Mapping, Sequence


def node_quadrant(lon: float, lat: float, mid_lon: float, mid_lat: float) -> int:
    """Return quadrant id 0..3: SW=0, SE=1, NW=2, NE=3."""
    east = lon >= mid_lon
    north = lat >= mid_lat
    if not north and not east:
        return 0
    if not north and east:
        return 1
    if north and not east:
        return 2
    return 3


def partition_report(
        nodes: Sequence[Mapping],
        edges: Sequence[Mapping],
        *,
        mid_lon: float | None = None,
        mid_lat: float | None = None,
) -> dict:
    """Partition nodes by lon/lat midlines; count border edges.

    ``nodes`` entries need ``node_id`` (or ``id``) and ``lon``/``lat``
    (or ``x``/``y``). ``edges`` need ``from_node``/``to_node``.
    """
    coords: dict = {}
    lons: list[float] = []
    lats: list[float] = []
    for n in nodes:
        if not isinstance(n, Mapping):
            continue
        nid = n.get("node_id", n.get("id"))
        lon = n.get("lon", n.get("x"))
        lat = n.get("lat", n.get("y"))
        if nid is None or lon is None or lat is None:
            continue
        try:
            lon_f, lat_f = float(lon), float(lat)
        except (TypeError, ValueError):
            continue
        coords[nid] = (lon_f, lat_f)
        lons.append(lon_f)
        lats.append(lat_f)
    if not coords:
        return {"ok": False, "error": "no nodes with coordinates"}
    if mid_lon is None:
        mid_lon = (min(lons) + max(lons)) / 2.0
    if mid_lat is None:
        mid_lat = (min(lats) + max(lats)) / 2.0
    part: dict = {nid: node_quadrant(lon, lat, mid_lon, mid_lat)
                  for nid, (lon, lat) in coords.items()}
    counts = [0, 0, 0, 0]
    for q in part.values():
        counts[q] += 1
    border = 0
    internal = 0
    skipped = 0
    for e in edges:
        if not isinstance(e, Mapping):
            skipped += 1
            continue
        a, b = e.get("from_node"), e.get("to_node")
        if a not in part or b not in part:
            skipped += 1
            continue
        if part[a] == part[b]:
            internal += 1
        else:
            border += 1
    return {
        "ok": True,
        "mid_lon": mid_lon,
        "mid_lat": mid_lat,
        "node_count": len(part),
        "quadrant_node_counts": counts,
        "edges_internal": internal,
        "edges_border": border,
        "edges_skipped": skipped,
        "border_fraction": (
            border / (border + internal) if (border + internal) else 0.0
        ),
        "note": "research helper; no package write; no invented directionality",
    }


def dijkstra_cost(adj: Sequence[Sequence[tuple[int, float]]],
                  source: int, target: int) -> float | None:
    """Single-source Dijkstra to one target. ``adj[u]`` = ``(v, weight)``."""
    if source == target:
        return 0.0
    n = len(adj)
    if source < 0 or source >= n or target < 0 or target >= n:
        return None
    dist = [float("inf")] * n
    dist[source] = 0.0
    heap: list[tuple[float, int]] = [(0.0, source)]
    while heap:
        d, u = heappop(heap)
        if d > dist[u]:
            continue
        if u == target:
            return d
        for v, w in adj[u]:
            nd = d + w
            if nd < dist[v]:
                dist[v] = nd
                heappush(heap, (nd, v))
    return None


def dijkstra_to_set(adj: Sequence[Sequence[tuple[int, float]]],
                    source: int,
                    targets: set[int]) -> dict[int, float]:
    """Distances from ``source`` to every reached node in ``targets``."""
    out: dict[int, float] = {}
    if source in targets:
        out[source] = 0.0
    if not targets:
        return out
    n = len(adj)
    if source < 0 or source >= n:
        return out
    remaining = set(targets)
    dist = [float("inf")] * n
    dist[source] = 0.0
    heap: list[tuple[float, int]] = [(0.0, source)]
    while heap and remaining:
        d, u = heappop(heap)
        if d > dist[u]:
            continue
        if u in remaining:
            out[u] = d
            remaining.discard(u)
        for v, w in adj[u]:
            nd = d + w
            if nd < dist[v]:
                dist[v] = nd
                heappush(heap, (nd, v))
    return out


def split_adjacency(
        adj: Sequence[Sequence[tuple[int, float]]],
        partitions: Sequence[int],
) -> tuple[list[list[list[tuple[int, float]]]], list[tuple[int, int, float]], set[int]]:
    """Split a dense adjacency into per-partition internal graphs + border edges.

    Returns ``(internal_adjs, border_edges, border_nodes)`` where
    ``internal_adjs[q]`` has the same node index space as ``adj`` but only
    edges whose endpoints share partition ``q``. Border edges are directed
    ``(u, v, w)`` with ``partitions[u] != partitions[v]``.
    """
    n = len(adj)
    if len(partitions) != n:
        raise ValueError("partitions length must match adj")
    n_parts = (max(partitions) + 1) if partitions else 0
    internal: list[list[list[tuple[int, float]]]] = [
        [[] for _ in range(n)] for _ in range(n_parts)
    ]
    border: list[tuple[int, int, float]] = []
    border_nodes: set[int] = set()
    for u in range(n):
        pu = partitions[u]
        for v, w in adj[u]:
            if partitions[v] == pu:
                internal[pu][u].append((v, w))
            else:
                border.append((u, v, w))
                border_nodes.add(u)
                border_nodes.add(v)
    return internal, border, border_nodes


def build_border_overlay(
        internal_adjs: Sequence[Sequence[Sequence[tuple[int, float]]]],
        partitions: Sequence[int],
        border_nodes: set[int],
        border_edges: Sequence[tuple[int, int, float]],
) -> list[list[tuple[int, float]]]:
    """Contracted border graph: cross edges + intra-partition border SP.

    For each partition, run Dijkstra from every border node through that
    partition's internal adjacency to other border nodes in the same
    partition, then add those distances as overlay edges. Cross-partition
    border edges are added as-is. Overlay uses the full node index space
    but only border nodes are meaningful sources/targets.
    """
    n = len(partitions)
    overlay: list[list[tuple[int, float]]] = [[] for _ in range(n)]
    by_part: dict[int, list[int]] = {}
    for b in border_nodes:
        by_part.setdefault(partitions[b], []).append(b)
    for q, nodes_q in by_part.items():
        if q < 0 or q >= len(internal_adjs):
            continue
        target_set = set(nodes_q)
        iadj = internal_adjs[q]
        for b in nodes_q:
            reached = dijkstra_to_set(iadj, b, target_set)
            for t, d in reached.items():
                if t != b and d < float("inf"):
                    overlay[b].append((t, d))
    for u, v, w in border_edges:
        overlay[u].append((v, w))
    return overlay


def stitched_cost(
        s: int,
        t: int,
        partitions: Sequence[int],
        internal_adjs: Sequence[Sequence[Sequence[tuple[int, float]]]],
        overlay: Sequence[Sequence[tuple[int, float]]],
        border_nodes: set[int],
) -> float | None:
    """Same-OD stitched cost via border overlay (multi-partition safe).

    When ``s`` and ``t`` share a partition, uses that partition's internal
    adjacency only. Otherwise: distances from ``s`` to border(s) in ``qs``,
    Dijkstra on the border overlay seeded with those labels, then append
    distances from border(t) to ``t`` inside ``qt``.
    """
    n = len(partitions)
    if s < 0 or t < 0 or s >= n or t >= n:
        return None
    qs, qt = partitions[s], partitions[t]
    if qs == qt:
        return dijkstra_cost(internal_adjs[qs], s, t)
    border_s = {b for b in border_nodes if partitions[b] == qs}
    border_t = {b for b in border_nodes if partitions[b] == qt}
    if not border_s or not border_t:
        return None
    dist_s = dijkstra_to_set(internal_adjs[qs], s, border_s)
    if not dist_s:
        return None
    dist_t = dijkstra_to_set(internal_adjs[qt], t, border_t)
    if not dist_t:
        return None
    # Seed overlay Dijkstra with s→border labels.
    dist = [float("inf")] * n
    heap: list[tuple[float, int]] = []
    for b, d0 in dist_s.items():
        dist[b] = d0
        heappush(heap, (d0, b))
    while heap:
        d, u = heappop(heap)
        if d > dist[u]:
            continue
        for v, w in overlay[u]:
            nd = d + w
            if nd < dist[v]:
                dist[v] = nd
                heappush(heap, (nd, v))
    best: float | None = None
    for b, dt in dist_t.items():
        if dist[b] < float("inf"):
            total = dist[b] + dt
            if best is None or total < best:
                best = total
    return best


def compare_full_vs_stitched(
        adj: Sequence[Sequence[tuple[int, float]]],
        partitions: Sequence[int],
        pairs: Sequence[tuple[int, int]],
) -> dict:
    """Compare full-graph Dijkstra vs border-overlay stitch on the same ODs.

    Returns machine-readable parity counts. Never fabricates costs.
    """
    internal, border_edges, border_nodes = split_adjacency(adj, partitions)
    overlay = build_border_overlay(
        internal, partitions, border_nodes, border_edges,
    )
    rows: list[dict] = []
    equal = 0
    stitched_worse = 0
    stitched_better = 0  # should be 0 if overlay is complete
    missing = 0
    for s, t in pairs:
        full = dijkstra_cost(adj, s, t)
        stitch = stitched_cost(
            s, t, partitions, internal, overlay, border_nodes,
        )
        status = "missing"
        delta = None
        if full is None and stitch is None:
            status = "both_unreachable"
            missing += 1
        elif full is None:
            status = "full_unreachable"
            missing += 1
        elif stitch is None:
            status = "stitch_unreachable"
            missing += 1
        else:
            delta = stitch - full
            # float tolerance for accumulated SP sums
            if abs(delta) <= 1e-6 * max(1.0, abs(full)):
                status = "equal"
                equal += 1
            elif delta > 0:
                status = "stitched_worse"
                stitched_worse += 1
            else:
                status = "stitched_better"
                stitched_better += 1
        rows.append({
            "s": s, "t": t,
            "qs": partitions[s], "qt": partitions[t],
            "full_m": full, "stitch_m": stitch,
            "delta_m": delta, "status": status,
        })
    return {
        "ok": True,
        "pairs": len(pairs),
        "border_nodes": len(border_nodes),
        "border_edges": len(border_edges),
        "equal": equal,
        "stitched_worse": stitched_worse,
        "stitched_better": stitched_better,
        "missing": missing,
        "rows": rows,
        "note": (
            "Border overlay = cross edges + intra-partition border SP. "
            "Equal means stitch matched full on same OD; worse implies "
            "incomplete contraction or numeric drift."
        ),
    }
