"""Opt-in wall-time model for multi-shard tile encode (research).

Does not run production spool workers. Simulates per-tile encode cost
against a shard plan so operators can compare sequential vs N-worker
makespan before enabling any real parallel path.
"""
from __future__ import annotations

import time
from collections.abc import Callable, Iterable, Sequence

from .shard_plan import plan_shards, shard_balance


def simulate_encode(
        tiles: Sequence[tuple[int, int, int]],
        *,
        shards: int,
        cost_fn: Callable[[tuple[int, int, int]], float] | None = None,
        workers: int | None = None,
) -> dict:
    """Estimate sequential vs parallel makespan from per-tile costs.

    ``cost_fn`` returns a relative cost (default: 1.0 per tile).
    ``workers`` defaults to ``shards`` (one worker per shard).
    """
    if shards < 1:
        raise ValueError("shards must be >= 1")
    n_workers = shards if workers is None else int(workers)
    if n_workers < 1:
        raise ValueError("workers must be >= 1")
    cost_fn = cost_fn or (lambda _t: 1.0)
    plan = plan_shards(tiles, shards=shards)
    shard_costs = [sum(cost_fn(t) for t in bucket) for bucket in plan]
    sequential = sum(shard_costs)
    # Greedy assign shards to workers by largest-remaining cost.
    loads = [0.0] * n_workers
    for c in sorted(shard_costs, reverse=True):
        i = loads.index(min(loads))
        loads[i] += c
    parallel = max(loads) if loads else 0.0
    bal = shard_balance(plan)
    return {
        "tiles": len(tiles),
        "shards": shards,
        "workers": n_workers,
        "sequential_cost": sequential,
        "parallel_makespan": parallel,
        "speedup": (sequential / parallel) if parallel > 0 else None,
        "worker_loads": loads,
        "shard_costs": shard_costs,
        "balance": bal,
        "note": (
            "Research estimate only — production encode remains sequential "
            "unless an owner-approved opt-in path is enabled."
        ),
    }


def wall_time_probe(
        tiles: Iterable[tuple[int, int, int]],
        *,
        shards: int,
        work_fn: Callable[[tuple[int, int, int]], None],
) -> dict:
    """Run ``work_fn`` sequentially per shard and record wall times.

    Single-process measurement of shard CPU work; not multi-process.
    """
    plan = plan_shards(tiles, shards=shards)
    shard_times: list[float] = []
    t_all = time.perf_counter()
    for bucket in plan:
        t0 = time.perf_counter()
        for tile in bucket:
            work_fn(tile)
        shard_times.append(time.perf_counter() - t0)
    total = time.perf_counter() - t_all
    return {
        "shards": shards,
        "tiles": sum(len(b) for b in plan),
        "shard_wall_s": shard_times,
        "sequential_wall_s": total,
        "max_shard_wall_s": max(shard_times) if shard_times else 0.0,
        "note": "Single-process shard timing; multi-process not launched here",
    }
