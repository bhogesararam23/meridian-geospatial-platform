"""Deterministic tile-shard plans for parallel encode research.

Does not change the production single-worker spool path. Shards are
stable partitions of ``(z,x,y)`` keys so workers can claim disjoint
work without a distributed coordinator when co-located.
"""
from __future__ import annotations

from collections.abc import Iterable, Sequence


def shard_index(z: int, x: int, y: int, *, shards: int) -> int:
    """Stable shard id in ``[0, shards)`` for a tile key."""
    if shards < 1:
        raise ValueError("shards must be >= 1")
    # Mix zoom so low-z tiles do not all land in shard 0.
    h = (z * 73856093) ^ (x * 19349663) ^ (y * 83492791)
    return h % shards


def plan_shards(
        tiles: Iterable[tuple[int, int, int]],
        *,
        shards: int,
) -> list[list[tuple[int, int, int]]]:
    """Partition tile keys into ``shards`` sorted lists."""
    if shards < 1:
        raise ValueError("shards must be >= 1")
    buckets: list[list[tuple[int, int, int]]] = [[] for _ in range(shards)]
    for t in tiles:
        z, x, y = t
        buckets[shard_index(z, x, y, shards=shards)].append((z, x, y))
    for b in buckets:
        b.sort()
    return buckets


def shard_balance(plan: Sequence[Sequence[tuple[int, int, int]]]) -> dict:
    """Report load balance across shards (research metric)."""
    counts = [len(s) for s in plan]
    total = sum(counts)
    return {
        "shards": len(plan),
        "total_tiles": total,
        "counts": counts,
        "max": max(counts) if counts else 0,
        "min": min(counts) if counts else 0,
        "spread": (max(counts) - min(counts)) if counts else 0,
        "note": "Planning only — production encode path remains sequential unless opted in",
    }
