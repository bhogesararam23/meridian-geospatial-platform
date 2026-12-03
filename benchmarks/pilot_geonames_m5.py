#!/usr/bin/env python3
"""GEO-0007 M5 real-data pilot: ingest bounded GeoNames country slices
through the full ingest_dataset pipeline, then rebuild release + search
index. Runs workers until every submitted workflow completes.

Usage:
  python benchmarks/pilot_geonames_m5.py [--workers N] [--only CC,CC]

Country slices are bounded by adapter max_records (file order ~=
geonameid, oldest/largest features first) — the truncation warning is
preserved in extraction output, never silent.
"""
from __future__ import annotations

import argparse
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# (country, max_records) — bounded slices for pipeline throughput;
# small countries ingested whole. feature_classes P+A always.
PILOT = [
    ("FR", 3000), ("DE", 2500), ("GR", 3000), ("EG", 3000),
    ("SA", 2500), ("IL", 2500), ("NP", 3000), ("BD", 2500),
    ("TH", 3000), ("JP", 3000), ("KR", 2500), ("TW", 2500),
    ("VN", 3000), ("UA", 3000), ("KZ", 2500), ("AM", 2500),
    ("GE", 3000), ("MN", 2500),
]

MAPPING_PATH = "mappings/geonames.mapping.json"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--only", default=None,
                    help="comma-separated country codes")
    args = ap.parse_args()

    from meridian.db import connect
    from meridian.pipeline import build_engine
    from meridian.workflow.worker import Worker

    conn = connect()
    eng = build_engine(conn)

    wanted = None
    if args.only:
        wanted = {c.strip().upper() for c in args.only.split(",")}
    jobs = [(cc, cap) for cc, cap in PILOT
            if wanted is None or cc in wanted]
    if not jobs:
        print("no pilot countries selected")
        return 1

    # submit all ingest workflows up front — workers drain the queue
    wfs = {}
    for cc, cap in jobs:
        kwargs = {"feature_classes": ["P", "A"]}
        if cap:
            kwargs["max_records"] = cap
        sub = eng.submit("ingest_dataset", {
            "dataset_id": "geonames",
            "licence_domain": "open",
            "adapter": "geonames",
            "url": f"https://download.geonames.org/export/dump/{cc}.zip",
            "adapter_kwargs": kwargs,
            "mapping_path": MAPPING_PATH,
            "entity_class": "place",
            "quality_profile": "default",
            "match_config": {"entity_class": "place"},
        }, idempotency_key=f"pilot-geonames-{cc.lower()}-1")
        wfs[sub["workflow_id"]] = cc
        print(f"submitted {cc} cap={cap} -> {sub['workflow_id']}",
              flush=True)
    conn.commit()

    # drain with N worker threads on independent connections
    stop = threading.Event()
    engines = [build_engine(connect()) for _ in range(args.workers)]
    workers = [Worker(e, worker_id=f"pilot-w{i}", lease_ttl=300)
               for i, e in enumerate(engines)]

    def loop(w):
        while not stop.is_set():
            try:
                if w.run_once() is None:
                    time.sleep(0.3)
            except Exception:  # noqa: BLE001 — worker survives
                time.sleep(1.0)

    threads = [threading.Thread(target=loop, args=(w,), daemon=True)
               for w in workers]
    for t in threads:
        t.start()

    t0 = time.time()
    try:
        while True:
            rows = conn.execute(
                "SELECT workflow_id, status FROM workflows"
                " WHERE workflow_id = ANY(%s::uuid[])",
                (list(wfs),)).fetchall()
            conn.commit()
            done = sum(1 for _, s in rows if s in
                       ("completed", "failed"))
            if done == len(wfs):
                break
            if time.time() - t0 > 6 * 3600:
                print("TIMEOUT waiting for workflows", flush=True)
                return 2
            time.sleep(5)
            print(f"[{int(time.time()-t0)}s] {done}/{len(wfs)} done",
                  flush=True)
    finally:
        stop.set()
        for t in threads:
            t.join(timeout=15)

    for wf, cc in wfs.items():
        st, err = conn.execute(
            "SELECT status, error FROM workflows WHERE workflow_id=%s",
            (wf,)).fetchone()
        ents = conn.execute(
            "SELECT count(*) FROM entities e JOIN provenance_links pl"
            " ON pl.to_id=e.entity_id AND pl.to_type='entity'"
            " JOIN source_records sr ON sr.source_record_id=pl.from_id"
            " WHERE sr.dataset_id='geonames'").fetchone()[0]
        print(f"{cc}: {st} {err or ''}", flush=True)
    print("geonames-derived entities:", ents, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
