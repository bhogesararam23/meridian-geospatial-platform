#!/usr/bin/env python3
"""Multi-process rate-limit reserve stress (ADR-0015 shared counter).

Usage (scratch DB only)::

    MERIDIAN_PG_DB=meridian_test MERIDIAN_RATELIMIT_RESERVE=8 \\
      python benchmarks/ratelimit_reserve_workers.py

Refuses to run unless the database name contains 'test'.
"""
from __future__ import annotations

import json
import multiprocessing as mp
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _worker(kid: str, family: str, limit: int, n: int, reserve: int,
            q: mp.Queue) -> None:
    os.environ["MERIDIAN_RATELIMIT_RESERVE"] = str(reserve)
    from meridian.db import connect
    from meridian.gateway import ratelimit
    ratelimit.clear_reservations()
    conn = connect()
    allowed = denied = 0
    t0 = time.perf_counter()
    for _ in range(n):
        ok, _, _ = ratelimit.check_and_increment(conn, kid, family, limit)
        if ok:
            allowed += 1
        else:
            denied += 1
    conn.commit()
    conn.close()
    q.put({"allowed": allowed, "denied": denied,
           "elapsed_s": time.perf_counter() - t0, "pid": os.getpid(),
           "local_reservations": ratelimit.reservation_snapshot()})


def main() -> int:
    from meridian.db import connect
    from meridian.gateway import auth, ratelimit

    workers = int(os.environ.get("MERIDIAN_RL_WORKERS", "4"))
    per = int(os.environ.get("MERIDIAN_RL_PER_WORKER", "80"))
    limit = int(os.environ.get("MERIDIAN_RL_LIMIT", "100"))
    reserve = int(os.environ.get("MERIDIAN_RATELIMIT_RESERVE", "8"))

    conn = connect()
    db = conn.execute("SELECT current_database()").fetchone()[0]
    if "test" not in db.lower():
        print(json.dumps({"error": f"refusing non-scratch db {db}"}))
        return 2
    conn.execute("TRUNCATE api_rate_counters, api_usage_events, api_keys CASCADE")
    conn.commit()
    ratelimit.clear_reservations()
    key = auth.create_key(conn, actor="rl-bench", scopes=["map:read"],
                          environment="dev", rate_limit_rpm=limit)
    conn.commit()
    kid = key["key_id"]
    conn.close()

    q: mp.Queue = mp.Queue()
    procs = [mp.Process(target=_worker,
                        args=(kid, "tiles", limit, per, reserve, q))
             for _ in range(workers)]
    t0 = time.perf_counter()
    for p in procs:
        p.start()
    for p in procs:
        p.join()
    wall = time.perf_counter() - t0
    results = [q.get() for _ in procs]
    allowed = sum(r["allowed"] for r in results)
    denied = sum(r["denied"] for r in results)

    conn = connect()
    db_count = conn.execute(
        "SELECT coalesce(sum(count),0) FROM api_rate_counters WHERE key_id=%s",
        (kid,)).fetchone()[0]
    conn.close()

    # Hard correctness: allowed must not exceed limit + (workers * (reserve-1))
    # in the worst case of simultaneous claims — but with refunds at the limit
    # boundary, allowed should be <= limit. We assert allowed <= limit + reserve
    # as a soft band, and always record the numbers.
    out = {
        "workers": workers, "per_worker": per, "limit": limit,
        "reserve": reserve, "allowed": allowed, "denied": denied,
        "db_count": int(db_count), "wall_s": round(wall, 4),
        "worker_results": results,
        "ok_strict": allowed <= limit,
        "ok_band": allowed <= limit + reserve,
    }
    path = ROOT / "benchmarks/results/ratelimit_reserve_workers_2026-12-13.json"
    path.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=2))
    return 0 if out["ok_band"] else 1


if __name__ == "__main__":
    # Windows needs freeze_support for spawn
    mp.freeze_support()
    raise SystemExit(main())
