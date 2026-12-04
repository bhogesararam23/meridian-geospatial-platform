#!/usr/bin/env python3
"""Regional pilot driver (GEO-0011 M9-C).

Submits one ``promote_region`` workflow per region (country list) and
drains them with N worker threads. Each workflow derives the region's
staged records from the bulk-staged GeoNames snapshots and pushes them
through the governed map -> match -> quality -> propose -> verify ->
decide stages. Idempotent per (region, snapshots): re-running replays.

Usage:
  python scripts/promote_regions.py --features-sha SHA --alt-sha SHA \
      --region CH --region NZ --classes P,A [--min-population N] \
      [--workers 4]
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--features-sha", required=True)
    ap.add_argument("--alt-sha")
    ap.add_argument("--region", action="append", required=True,
                    help="comma-separated country codes forming ONE "
                         "region (repeatable)")
    ap.add_argument("--classes", default="P,A")
    ap.add_argument("--min-population", type=int, default=None)
    ap.add_argument("--run-tag", default="1",
                    help="part of the idempotency key; bump to resubmit "
                         "after a cancelled/failed run")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--timeout-s", type=int, default=6 * 3600)
    args = ap.parse_args()

    from meridian.db import connect
    from meridian.ingest.region import region_key
    from meridian.pipeline import build_engine

    classes = [c.strip().upper() for c in args.classes.split(",")
               if c.strip()] or None
    conn = connect()
    eng = build_engine(conn)
    wfs: dict[str, str] = {}
    for reg in args.region:
        ccs = [c.strip().upper() for c in reg.split(",") if c.strip()]
        key = region_key(ccs, classes, args.min_population, args.alt_sha)
        sub = eng.submit("promote_region", {
            "dataset_id": "geonames", "licence_domain": "open",
            "adapter": f"geonames-staged:{key}",
            "feature_snapshot": args.features_sha,
            "alt_snapshot": args.alt_sha,
            "countries": ccs, "feature_classes": classes,
            "min_population": args.min_population,
            "mapping_path": "mappings/geonames.mapping.json",
            "entity_class": "place", "quality_profile": "default",
            "match_config": {"entity_class": "place"},
        }, idempotency_key=f"promote-geonames-{key}-{args.features_sha[:8]}"
                        f"-r{args.run_tag}")
        wfs[sub["workflow_id"]] = "+".join(ccs)
        print(f"submitted {'+'.join(ccs)} -> {sub['workflow_id']}",
              flush=True)
    conn.commit()

    # Workers are separate PROCESSES: threads in one interpreter share a
    # GIL, so 4 threads used ~1 core while Postgres idled (measured:
    # ~105% CPU for the driver, backends 'idle in transaction').
    import os
    import subprocess
    procs = [subprocess.Popen(
        [sys.executable, "-m", "meridian", "workflow", "run", "--daemon",
         "--worker-id", f"promote-p{i}-{os.getpid()}",
         "--lease-ttl", "1800", "--poll", "0.5"],
        cwd=str(ROOT), stdout=subprocess.DEVNULL)
        for i in range(args.workers)]
    t0 = time.time()
    try:
        while True:
            rows = conn.execute(
                "SELECT workflow_id, status FROM workflows"
                " WHERE workflow_id = ANY(%s::uuid[])",
                (list(wfs),)).fetchall()
            conn.commit()
            done = sum(1 for _, s in rows if s in ("completed", "failed"))
            print(f"[{int(time.time() - t0)}s] {done}/{len(wfs)} done",
                  flush=True)
            if done == len(wfs):
                break
            if time.time() - t0 > args.timeout_s:
                print("TIMEOUT", flush=True)
                return 2
            time.sleep(10)
    finally:
        for p_ in procs:
            p_.terminate()
        for p_ in procs:
            try:
                p_.wait(timeout=30)
            except subprocess.TimeoutExpired:
                p_.kill()

    rc = 0
    for wf, name in wfs.items():
        st, err = conn.execute(
            "SELECT status, error FROM workflows WHERE workflow_id=%s",
            (wf,)).fetchone()
        stages = conn.execute(
            "SELECT stage, status, output FROM workflow_stages"
            " WHERE workflow_id=%s ORDER BY seq", (wf,)).fetchall()
        summ = {n: (o if n in ("decide",) else None) for n, _, o in stages}
        print(json.dumps({"region": name, "workflow": wf, "status": st,
                          "error": err,
                          "stages": [(n, s) for n, s, _ in stages],
                          "decide": summ.get("decide")}, default=str),
              flush=True)
        if st != "completed":
            rc = 1
    return rc


if __name__ == "__main__":
    sys.exit(main())
