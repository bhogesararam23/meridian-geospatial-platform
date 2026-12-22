#!/usr/bin/env python3
"""Build a non-activating PMTiles candidate from the local M5 pilot.

Submits ``tile_build`` with ``skip_activate`` and a distinct tileset
key, then drains the workflow. Does not retire the active tileset.
Writes a small JSON report. Does not print database credentials.
"""
from __future__ import annotations

import argparse
import ctypes
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from ctypes import wintypes
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# Distinct from the BUILD 1.2 candidate `rel-m5-pilot-01-spool-webmerc`
# so register_tileset does not refuse a different sha under one key.
TILESET_BASE = "rel-m5-pilot-01-spool13"
ACTIVE_KEY = "rel-m5-pilot-01-adr0016-webmerc"
RELEASE_KEY = "rel-m5-pilot-01"
ZOOMS = list(range(0, 8))
REQUIRED_BUILD_VERSION = "1.3"


def _ensure_pilot_db() -> dict[str, str | None]:
    """Pin env to the pilot PostGIS on 55432 (not meridian-deploy:55433).

    Mutates ``os.environ``. Returns the previous values for keys it
    touches so callers/tests can restore (required for unittest discover
    isolation — do not leave CI on 55432).
    """
    keys = (
        "MERIDIAN_PG_HOST",
        "MERIDIAN_PG_PORT",
        "MERIDIAN_PG_USER",
        "MERIDIAN_PG_DB",
        "MERIDIAN_PG_PASSWORD",
    )
    previous = {k: os.environ.get(k) for k in keys}
    # Force host/port/db even when a shell already exports MERIDIAN_PG_*.
    os.environ["MERIDIAN_PG_HOST"] = "127.0.0.1"
    os.environ["MERIDIAN_PG_PORT"] = "55432"
    os.environ["MERIDIAN_PG_USER"] = "meridian"
    os.environ["MERIDIAN_PG_DB"] = "meridian"
    if not os.environ.get("MERIDIAN_PG_PASSWORD"):
        docker = shutil.which("docker")
        if docker is None:
            raise SystemExit("docker not found on PATH; cannot read POSTGRES_PASSWORD")
        raw = subprocess.check_output(
            [docker, "exec", "meridian-geospatial-platform-postgis-1",
             "printenv", "POSTGRES_PASSWORD"],
            text=True)
        os.environ["MERIDIAN_PG_PASSWORD"] = raw.strip()
    return previous


def _restore_pg_env(previous: dict[str, str | None]) -> None:
    """Undo :func:`_ensure_pilot_db` mutations."""
    for k, v in previous.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v


def _rss_mb() -> float:
    class Counters(ctypes.Structure):
        _fields_ = [
            ("cb", wintypes.DWORD),
            ("PageFaultCount", wintypes.DWORD),
            ("PeakWorkingSetSize", ctypes.c_size_t),
            ("WorkingSetSize", ctypes.c_size_t),
            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
            ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
            ("PagefileUsage", ctypes.c_size_t),
            ("PeakPagefileUsage", ctypes.c_size_t),
        ]

    counters = Counters()
    counters.cb = ctypes.sizeof(Counters)
    kernel = ctypes.windll.kernel32
    fn = kernel.K32GetProcessMemoryInfo
    fn.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
    fn.restype = wintypes.BOOL
    ok = fn(kernel.GetCurrentProcess(), ctypes.byref(counters), counters.cb)
    if not ok:
        return 0.0
    return counters.WorkingSetSize / (1024 * 1024)


def _free_gb(path: str) -> float:
    free = ctypes.c_ulonglong(0)
    ctypes.windll.kernel32.GetDiskFreeSpaceExW(
        path, None, None, ctypes.byref(free))
    return free.value / (1024 ** 3)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--tileset-base", default=TILESET_BASE)
    ap.add_argument("--idempotency-key",
                    default="tile-spool13-candidate-m5-z0-7-bv1.3")
    ap.add_argument("--report", type=Path,
                    default=ROOT / "benchmarks" / "results"
                    / "tile_spool_candidate.json")
    args = ap.parse_args()
    _ensure_pilot_db()
    os.environ.setdefault(
        "MERIDIAN_STORE",
        "local://D:/meridian-geospatial-platform/data/artifacts")

    from meridian.db import connect
    from meridian.pipeline import build_engine
    from meridian.tile.engine import BUILD_VERSION
    from meridian.workflow.worker import Worker

    if BUILD_VERSION != REQUIRED_BUILD_VERSION:
        print(f"refusing: BUILD_VERSION={BUILD_VERSION!r} "
              f"!= {REQUIRED_BUILD_VERSION!r}", flush=True)
        return 2

    tileset_base = args.tileset_base
    conn = connect()
    before = conn.execute(
        "SELECT tileset_key, status, tile_count, pmtiles_sha256"
        " FROM tile_tilesets WHERE tileset_key=%s",
        (ACTIVE_KEY,)).fetchone()
    if not before or before[1] != "active":
        print("refusing: active tileset is not the expected ADR-0016 row",
              flush=True)
        return 2
    eng = build_engine(conn)
    sub = eng.submit("tile_build", {
        "release_key": RELEASE_KEY,
        "matrix_ids": ["webmerc"],
        "zooms": ZOOMS,
        "tileset_key": tileset_base,
        "skip_activate": True,
        "store_spec": os.environ["MERIDIAN_STORE"],
        "build_meta": {"tile_build_version": BUILD_VERSION,
                       "spool_candidate": True},
    }, idempotency_key=args.idempotency_key)
    conn.commit()
    parent = sub["workflow_id"]
    print(f"submitted {parent} replay={sub.get('idempotent_replay')}",
          flush=True)

    stop = threading.Event()
    peak = {"rss_mb": 0.0}
    disk0 = _free_gb("D:\\")
    disk_min = {"gb": disk0}
    temp_path = os.environ.get("TEMP", "C:\\")
    temp0 = _free_gb(temp_path)
    temp_min = {"gb": temp0}

    def sample():
        while not stop.is_set():
            peak["rss_mb"] = max(peak["rss_mb"], _rss_mb())
            disk_min["gb"] = min(disk_min["gb"], _free_gb("D:\\"))
            temp_min["gb"] = min(temp_min["gb"], _free_gb(temp_path))
            time.sleep(5)

    threading.Thread(target=sample, daemon=True).start()

    def loop(worker):
        while not stop.is_set():
            try:
                if worker.run_once() is None:
                    time.sleep(0.4)
            except Exception as exc:  # noqa: BLE001
                print(f"worker error: {type(exc).__name__}: {exc}",
                      flush=True)
                time.sleep(1)

    threads = []
    for i in range(args.workers):
        wconn = connect()
        weng = build_engine(wconn)
        worker = Worker(weng, worker_id=f"spool-w{i}", lease_ttl=900)
        th = threading.Thread(target=loop, args=(worker,), daemon=True)
        th.start()
        threads.append(th)

    t0 = time.time()
    status = "running"
    error = None
    while True:
        row = conn.execute(
            "SELECT status, error FROM workflows WHERE workflow_id=%s",
            (parent,)).fetchone()
        conn.commit()
        status = row[0]
        error = row[1]
        kids = conn.execute(
            "SELECT status, count(*) FROM workflows"
            " WHERE correlation_id=%s GROUP BY status",
            (parent,)).fetchall()
        conn.commit()
        print(f"[{int(time.time()-t0)}s] parent={status} "
              f"children={dict(kids)} rss={peak['rss_mb']:.0f}MB",
              flush=True)
        if status in ("completed", "failed", "cancelled"):
            break
        if time.time() - t0 > 3 * 3600:
            status = "timeout"
            break
        time.sleep(15)
    stop.set()
    for th in threads:
        th.join(timeout=5)

    candidate_key = f"{tileset_base}-webmerc"
    cand = conn.execute(
        "SELECT status, tile_count, min_zoom, max_zoom, pmtiles_sha256,"
        " pmtiles_locator FROM tile_tilesets WHERE tileset_key=%s",
        (candidate_key,)).fetchone()
    active = conn.execute(
        "SELECT status, pmtiles_sha256 FROM tile_tilesets"
        " WHERE tileset_key=%s", (ACTIVE_KEY,)).fetchone()
    stages = conn.execute(
        "SELECT stage, status, attempt FROM workflow_stages"
        " WHERE workflow_id=%s ORDER BY seq", (parent,)).fetchall()
    conn.close()
    report = {
        "parent_workflow": parent,
        "parent_status": status,
        "parent_error": error,
        "stages": [{"stage": s, "status": st, "attempt": a}
                   for s, st, a in stages],
        "wall_s": round(time.time() - t0, 1),
        "workers": args.workers,
        "peak_rss_mb": round(peak["rss_mb"], 1),
        "disk_d_free_gb_start": round(disk0, 2),
        "disk_d_free_gb_min": round(disk_min["gb"], 2),
        "temp_free_gb_start": round(temp0, 2),
        "temp_free_gb_min": round(temp_min["gb"], 2),
        "candidate_key": candidate_key,
        "tile_build_version": BUILD_VERSION,
        "candidate": None if not cand else {
            "status": cand[0], "tile_count": cand[1],
            "min_zoom": cand[2], "max_zoom": cand[3],
            "sha256": cand[4], "locator": cand[5],
        },
        "active_unchanged": (
            active is not None and active[0] == "active"
            and active[1] == before[3]),
        "active_sha256": active[1] if active else None,
    }
    out = Path(args.report)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({k: report[k] for k in (
        "parent_status", "wall_s", "peak_rss_mb", "candidate",
        "active_unchanged")}, indent=2), flush=True)
    return 0 if status == "completed" and report["active_unchanged"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
