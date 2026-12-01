#!/usr/bin/env python3
"""GEO-0003 benchmarks — archive ingest/dedup/verify and profiler throughput.

Offline, deterministic-ish (timings vary). Run from repo root:
    python benchmarks/bench_pipeline.py [--mb 64] [--files 200]
Writes benchmarks/RESULTS.md.
"""
import argparse
import hashlib
import json
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.archive.store import ArchiveStore  # noqa: E402
from meridian.profiler.profiler import profile_file  # noqa: E402

MB = 1024 * 1024


def bench_archive(store: ArchiveStore, tmp: Path, mb: int):
    # deterministic pseudo-random payload (not crypto rand — reproducible-ish)
    block = hashlib.sha256(b"meridian-bench").digest() * (MB // 32 + 1)
    data = (block * (mb * MB // len(block) + 1))[: mb * MB]
    src = tmp / "big.bin"
    src.write_bytes(data)

    t0 = time.perf_counter()
    r1 = store.put_file(src)
    t1 = time.perf_counter()
    ingest_s = t1 - t0
    mb_s = mb / ingest_s

    src2 = tmp / "big-copy.bin"
    src2.write_bytes(data)
    t0 = time.perf_counter()
    r2 = store.put_file(src2)
    dedup_s = time.perf_counter() - t0

    t0 = time.perf_counter()
    store.get(r1["sha256"])
    get_s = time.perf_counter() - t0

    t0 = time.perf_counter()
    rep = store.verify()
    verify_s = time.perf_counter() - t0

    return {
        "payload_mb": mb,
        "ingest_s": round(ingest_s, 3),
        "ingest_mib_s": round(mb_s, 1),
        "dedup_s": round(dedup_s, 3),
        "dedup_hit": r2["deduplicated"],
        "get_verify_s": round(get_s, 4),
        "store_verify_s": round(verify_s, 3),
        "store_verify_ok": rep["ok"],
        "entries": rep["entries"],
        "blobs_checked": rep["blobs_checked"],
    }


def bench_profiler(tmp: Path, nfiles: int, size_kb: int):
    payloads = {
        "geotiff": b"II*\x00" + b"\x08\x00\x00\x00" + b"\x00" * (size_kb * 1024 - 8),
        "geojson": (b'{"type":"FeatureCollection","features":['
                    + (b'{"type":"Feature","geometry":{"type":"Point","coordinates":[1,2]},"properties":{}},'
                       * (size_kb * 30))[:-1]
                    + b"]}"),
        "csv": b"a,b,c\n" + b"1,2,3\n" * (size_kb * 256),
        "unknown": os.urandom(size_kb * 1024),
    }
    results = {}
    for name, data in payloads.items():
        p = tmp / f"bench-{name}.bin"
        p.write_bytes(data[: size_kb * 1024] if len(data) >= size_kb * 1024
                      else data + b"\x00" * (size_kb * 1024 - len(data)))
        reps = 20
        t0 = time.perf_counter()
        for _ in range(reps):
            r = profile_file(p)
        dt = (time.perf_counter() - t0) / reps
        results[name] = {"format": r["format"], "confidence": r["confidence"],
                         "ms_per_file": round(dt * 1000, 3),
                         "file_kib": size_kb}
    return results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mb", type=int, default=64)
    ap.add_argument("--prof-kib", type=int, default=256)
    args = ap.parse_args()

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        store = ArchiveStore(tmp / "arc")
        arch = bench_archive(store, tmp, args.mb)
        prof = bench_profiler(tmp, 1, args.prof_kib)

    report = {
        "benchmark": "GEO-0003 pipeline",
        "python": sys.version.split()[0],
        "platform": os.name,
        "archive": arch,
        "profiler": prof,
    }
    out = ROOT / "benchmarks" / "RESULTS.md"
    out.write_text(
        "# GEO-0003 benchmark results\n\n"
        f"Run: `python benchmarks/bench_pipeline.py --mb {args.mb} --prof-kib {args.prof_kib}`\n\n"
        "```json\n" + json.dumps(report, indent=2) + "\n```\n",
        encoding="utf-8")
    print(json.dumps(report, indent=2))
    print(f"\nwrote {out}")


if __name__ == "__main__":
    main()
