#!/usr/bin/env python3
"""Rebuild dev-DB state after the accidental truncate_canonical wipe
(2026-12-03): re-run the M5 pilot ingests (GeoNames slices + GNIS DE),
rebuild release rel-m5-pilot-01, rebuild + activate the search index,
and rebuild + activate the Delaware TIGER routing graph.

Source archives are content-addressed under data/archive — acquire
dedupes by sha256 where possible. Idempotent workflow keys mean a
re-run resumes rather than duplicates.

Usage:
  python benchmarks/rebuild_m5_m6.py [--skip-ingest] [--skip-index]
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

GNIS_URL = ("https://prd-tnm.s3.amazonaws.com/StagedProducts/"
            "GeographicNames/DomesticNames/DomesticNames_DE_Text.zip")
TIGER_URLS = [
    "https://www2.census.gov/geo/tiger/TIGER2025/ROADS/"
    "tl_2025_10001_roads.zip",
    "https://www2.census.gov/geo/tiger/TIGER2025/ROADS/"
    "tl_2025_10003_roads.zip",
    "https://www2.census.gov/geo/tiger/TIGER2025/ROADS/"
    "tl_2025_10005_roads.zip",
]
RELEASE_KEY = "rel-m5-pilot-01"


def wait_workflows(conn, wf_ids, timeout_s=6 * 3600, label=""):
    t0 = time.time()
    while True:
        rows = conn.execute(
            "SELECT workflow_id, status, error FROM workflows"
            " WHERE workflow_id = ANY(%s::uuid[])",
            (list(wf_ids),)).fetchall()
        conn.commit()
        done = sum(1 for _, s, _ in rows if s in ("completed", "failed"))
        failed = [(str(w), e) for w, s, e in rows if s == "failed"]
        print(f"[{label} {int(time.time()-t0)}s] {done}/{len(rows)} "
              f"done", flush=True)
        if done == len(rows):
            return rows
        if failed:
            print(f"[{label}] FAILED: {failed}", flush=True)
            return rows
        if time.time() - t0 > timeout_s:
            print(f"[{label}] TIMEOUT", flush=True)
            return rows
        time.sleep(10)


def run_workers(engine_factories, stop):
    from meridian.workflow.worker import Worker
    engines = [f() for f in engine_factories]
    workers = [Worker(e, worker_id=f"rebuild-w{i}", lease_ttl=300)
               for i, e in enumerate(engines)]

    def loop(w):
        while not stop.is_set():
            try:
                if w.run_once() is None:
                    time.sleep(0.3)
            except Exception:  # noqa: BLE001
                time.sleep(1.0)

    ts = [threading.Thread(target=loop, args=(w,), daemon=True)
          for w in workers]
    for t in ts:
        t.start()
    return ts


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-ingest", action="store_true")
    ap.add_argument("--skip-index", action="store_true")
    ap.add_argument("--skip-routing", action="store_true")
    args = ap.parse_args()

    from meridian.db import connect
    from meridian.pipeline import build_engine
    from meridian.release.engine import ReleaseService

    conn = connect()
    eng = build_engine(conn)

    # ---------------- phase A: ingests -------------------------------
    if not args.skip_ingest:
        # GNIS Delaware (csv adapter, pipe-delimited DomesticNames)
        sub = eng.submit("ingest_dataset", {
            "dataset_id": "usgs-gnis",
            "licence_domain": "open",
            "adapter": "csv",
            "url": GNIS_URL,
            "adapter_kwargs": {
                "lon_column": "prim_long_dec",
                "lat_column": "prim_lat_dec",
                "id_column": "feature_id",
                "delimiter": "|",
                "skip_zero_coords": True,
            },
            "mapping_path": "mappings/gnis.mapping.json",
            "entity_class": "place",
            "quality_profile": "default",
            "match_config": {"entity_class": "place"},
        }, idempotency_key="pilot-gnis-de-1")
        gnis_wf = sub["workflow_id"]
        print(f"submitted GNIS -> {gnis_wf}", flush=True)
        conn.commit()

        # GeoNames pilot (subprocess runs its own submit + workers,
        # which also drain the GNIS workflow)
        print("running pilot_geonames_m5.py ...", flush=True)
        rc = subprocess.call(
            [sys.executable, str(ROOT / "benchmarks" /
                                 "pilot_geonames_m5.py"), "--workers", "4"],
            cwd=str(ROOT))
        if rc != 0:
            print(f"pilot script exited {rc}", flush=True)
            return rc

        rows = wait_workflows(conn, [gnis_wf], label="gnis")
        st = conn.execute(
            "SELECT status FROM workflows WHERE workflow_id=%s",
            (gnis_wf,)).fetchone()
        if not st or st[0] != "completed":
            print("GNIS ingest did not complete", flush=True)
            return 1

    n_ent = conn.execute("SELECT count(*) FROM entities").fetchone()[0]
    print(f"entities in DB: {n_ent}", flush=True)
    if n_ent == 0:
        print("no entities — aborting before release", flush=True)
        return 1

    # ---------------- phase B: release -------------------------------
    rel = ReleaseService(conn, actor="rebuild").build(
        {}, release_key=RELEASE_KEY)
    conn.commit()
    print(f"release built: {rel['release_key']} v? "
          f"id={rel['release_id']} features?", flush=True)
    rid = rel["release_id"]
    act = ReleaseService(conn, actor="rebuild").activate(
        rid, reason="rebuild after dev-DB reset")
    conn.commit()
    print(f"release activated: {act}", flush=True)

    # ---------------- phase C: index + routing ------------------------
    pending = {}
    if not args.skip_index:
        sub = eng.submit("search_index", {"release_key": RELEASE_KEY},
                         idempotency_key="rebuild-search-index-1")
        pending[sub["workflow_id"]] = "search_index"
        print(f"search_index -> {sub['workflow_id']}", flush=True)
    if not args.skip_routing:
        sub = eng.submit("routing_graph", {
            "dataset_id": "census-tiger-line",
            "sources": TIGER_URLS,
        }, idempotency_key="rebuild-routing-de-1")
        pending[sub["workflow_id"]] = "routing_graph"
        print(f"routing_graph -> {sub['workflow_id']}", flush=True)
    conn.commit()

    if pending:
        from meridian.db import connect as _c
        factories = [lambda: build_engine(_c()) for _ in range(4)]
        stop = threading.Event()
        threads = run_workers(factories, stop)
        try:
            rows = wait_workflows(conn, list(pending),
                                  label="index+routing")
        finally:
            stop.set()
            for t in threads:
                t.join(timeout=15)
        for wf, kind in pending.items():
            st = conn.execute(
                "SELECT status, error FROM workflows"
                " WHERE workflow_id=%s", (wf,)).fetchone()
            print(f"{kind} {wf}: {st}", flush=True)

    # ---------------- summary ----------------------------------------
    for r in conn.execute(
            "SELECT generation_id, status, node_count, edge_count"
            " FROM routing_graph_generations"):
        print("routing gen:", r, flush=True)
    for r in conn.execute(
            "SELECT generation_id, status FROM search_index_generations"):
        print("search gen:", r, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
