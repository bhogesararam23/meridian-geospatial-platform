"""Contraction Hierarchies research helpers (toy scale only).

Implements a minimal undirected CH with witness search suitable for
tiny graphs and parity tests. Not a production CH/CRP engine — no
customization, no stall-on-demand, no large-graph memory profile.
"""
from __future__ import annotations

from heapq import heappop, heappush
from collections.abc import Sequence


Adj = list[list[tuple[int, float]]]


def dijkstra(
        adj: Sequence[Sequence[tuple[int, float]]],
        source: int,
        target: int,
        *,
        forbidden: set[int] | None = None,
        limit: float | None = None,
) -> float | None:
    n = len(adj)
    if source < 0 or target < 0 or source >= n or target >= n:
        return None
    forbidden = forbidden or set()
    dist = [float("inf")] * n
    dist[source] = 0.0
    heap: list[tuple[float, int]] = [(0.0, source)]
    while heap:
        d, u = heappop(heap)
        if d > dist[u]:
            continue
        if u == target:
            return d
        if limit is not None and d > limit:
            continue
        for v, w in adj[u]:
            if v in forbidden:
                continue
            nd = d + w
            if nd < dist[v]:
                dist[v] = nd
                heappush(heap, (nd, v))
    return None if dist[target] == float("inf") else dist[target]


def _undirected_set(adj: Adj, u: int, v: int, w: float) -> None:
    """Insert or tighten undirected edge u—v weight w."""
    def _set(a: int, b: int) -> None:
        for i, (x, _) in enumerate(adj[a]):
            if x == b:
                if w < adj[a][i][1]:
                    adj[a][i] = (b, w)
                return
        adj[a].append((b, w))
    _set(u, v)
    _set(v, u)


def _remove_node_edges(adj: Adj, node: int) -> list[tuple[int, float]]:
    nbrs = list(adj[node])
    adj[node] = []
    for v, _ in nbrs:
        adj[v] = [(x, w) for x, w in adj[v] if x != node]
    return nbrs


def contract_with_witnesses(
        base_adj: Sequence[Sequence[tuple[int, float]]],
        order: Sequence[int],
) -> tuple[Adj, Adj, list[int]]:
    """Contract nodes in ``order``, adding witness-validated shortcuts.

    Returns ``(up, down, order)``. Upward edges go from lower to higher
    rank; downward are the reverse orientation of the same undirected
    contracted graph.
    """
    n = len(base_adj)
    work: Adj = [list(row) for row in base_adj]
    # Collect all final undirected edges (original + shortcuts) with ranks.
    contracted_edges: list[tuple[int, int, float]] = []
    remaining = set(range(n))
    for node in order:
        if node not in remaining:
            continue
        nbrs = _remove_node_edges(work, node)
        remaining.discard(node)
        for i in range(len(nbrs)):
            for j in range(i + 1, len(nbrs)):
                u, wu = nbrs[i]
                v, wv = nbrs[j]
                if u not in remaining or v not in remaining:
                    continue
                via = wu + wv
                # Witness: path avoiding ``node`` cheaper than via?
                wit = dijkstra(work, u, v, forbidden={node}, limit=via)
                if wit is not None and wit <= via + 1e-12:
                    continue
                _undirected_set(work, u, v, via)
        # Record residual edges incident to node before it vanished —
        # already removed; use nbrs for hierarchy arcs.
        for v, w in nbrs:
            contracted_edges.append((node, v, w))

    # Also keep edges among never-contracted pairs that remain in work
    # (should be empty if full order). Capture leftover.
    seen = set()
    for u in range(n):
        for v, w in work[u]:
            a, b = (u, v) if u < v else (v, u)
            if (a, b) in seen:
                continue
            seen.add((a, b))
            contracted_edges.append((u, v, w))

    rank = {node: i for i, node in enumerate(order)}
    up: Adj = [[] for _ in range(n)]
    down: Adj = [[] for _ in range(n)]
    for u, v, w in contracted_edges:
        if rank[u] < rank[v]:
            up[u].append((v, w))
            down[v].append((u, w))
        elif rank[v] < rank[u]:
            up[v].append((u, w))
            down[u].append((v, w))
    return up, down, list(order)


def edge_difference(adj: Sequence[Sequence[tuple[int, float]]], node: int) -> int:
    nbrs = [(v, w) for v, w in adj[node] if v != node]
    removed = len(nbrs)
    added = 0
    for i in range(len(nbrs)):
        for j in range(i + 1, len(nbrs)):
            a, _ = nbrs[i]
            b, _ = nbrs[j]
            if any(v == b for v, _ in adj[a]):
                continue
            added += 1
    return added - removed


def contract_order_by_edge_difference(
        adj: Sequence[Sequence[tuple[int, float]]],
) -> list[int]:
    scored = [(edge_difference(adj, i), i) for i in range(len(adj))]
    scored.sort()
    return [i for _, i in scored]


def query_up_down(
        up: Sequence[Sequence[tuple[int, float]]],
        down: Sequence[Sequence[tuple[int, float]]],
        source: int,
        target: int,
) -> float | None:
    """Bidirectional CH query: both searches climb toward higher rank.

    ``down`` is retained for callers/debugging; the query uses ``up`` from
    both source and target (meeting at a local importance maximum).
    """
    del down  # hierarchy reverse kept for future path unpacking
    n = len(up)
    if source < 0 or target < 0 or source >= n or target >= n:
        return None
    dist_f = [float("inf")] * n
    dist_b = [float("inf")] * n
    dist_f[source] = 0.0
    dist_b[target] = 0.0
    hf: list[tuple[float, int]] = [(0.0, source)]
    hb: list[tuple[float, int]] = [(0.0, target)]
    best = float("inf")
    settled_f: set[int] = set()
    settled_b: set[int] = set()
    while hf or hb:
        if hf:
            d, u = heappop(hf)
            if d <= dist_f[u]:
                settled_f.add(u)
                if u in settled_b:
                    best = min(best, dist_f[u] + dist_b[u])
                for v, w in up[u]:
                    nd = d + w
                    if nd < dist_f[v]:
                        dist_f[v] = nd
                        heappush(hf, (nd, v))
        if hb:
            d, u = heappop(hb)
            if d <= dist_b[u]:
                settled_b.add(u)
                if u in settled_f:
                    best = min(best, dist_f[u] + dist_b[u])
                for v, w in up[u]:
                    nd = d + w
                    if nd < dist_b[v]:
                        dist_b[v] = nd
                        heappush(hb, (nd, v))
    return None if best == float("inf") else best


def parity_report(
        adj: Sequence[Sequence[tuple[int, float]]],
        pairs: Sequence[tuple[int, int]],
        *,
        order: Sequence[int] | None = None,
) -> dict:
    """Compare Dijkstra vs witness-CH up/down query on the same ODs."""
    order = list(order) if order is not None else contract_order_by_edge_difference(adj)
    up, down, order = contract_with_witnesses(adj, order)
    rows = []
    equal = 0
    incomplete = 0
    for s, t in pairs:
        full = dijkstra(adj, s, t)
        ch = query_up_down(up, down, s, t)
        ok = (
            full is not None and ch is not None
            and abs(full - ch) < 1e-9
        )
        if ok:
            equal += 1
        if full is not None and ch is None:
            incomplete += 1
        rows.append({
            "s": s, "t": t,
            "dijkstra": full, "ch_up_down": ch, "equal": ok,
        })
    return {
        "pairs": len(pairs),
        "equal": equal,
        "incomplete_ch": incomplete,
        "order": list(order),
        "rows": rows,
        "note": (
            "Toy undirected CH with witness search — research only; "
            "not production CH/CRP and not wired into the router."
        ),
    }
