#!/usr/bin/env python3
"""Where does ``ProposalService.decide`` spend its time?

Submits N synthetic ``entity_create`` proposals shaped like mapped GeoNames
rows, records passing verdicts, then decides them while attributing wall time
to each SQL statement and to ``COMMIT``. The rows are synthetic: this measures
the write path only and says nothing about data quality or search accuracy.

The database is written to and never truncated. The script refuses any
database whose name does not contain ``test`` and refuses port 55432.

Usage (scratch PostGIS only):
    MERIDIAN_PG_DB=meridian_decide_bench_test python benchmarks/bench_decide.py --n 500
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _refuse() -> None:
    name = os.environ.get("MERIDIAN_PG_DB", "").lower()
    if "test" not in name:
        raise SystemExit("refusing: MERIDIAN_PG_DB must name a scratch *test* database")
    if os.environ.get("MERIDIAN_PG_PORT") == "55432":
        raise SystemExit("refusing: port 55432 is the pilot instance")


class TimedConn:
    """Connection proxy that attributes wall time to statements and commits."""

    def __init__(self, conn) -> None:
        self._conn = conn
        self.stats: dict[str, list[float]] = defaultdict(lambda: [0, 0.0])

    def _add(self, key: str, t0: float) -> None:
        entry = self.stats[key]
        entry[0] += 1
        entry[1] += time.perf_counter() - t0

    def execute(self, sql, params=None, **kw):
        t0 = time.perf_counter()
        try:
            return self._conn.execute(sql, params, **kw)
        finally:
            self._add(" ".join(str(sql).split())[:60], t0)

    def commit(self) -> None:
        t0 = time.perf_counter()
        self._conn.commit()
        self._add("COMMIT", t0)

    def __getattr__(self, name):
        return getattr(self._conn, name)


def _submit(ps, svc, n: int, tag: str) -> list[str]:
    svc.upsert_source("bench-provider", {"synthetic": True})
    svc.upsert_dataset("bench-decide", "bench-provider", {"synthetic": True})
    run = svc.begin_extraction("0" * 64, "bench-decide", "geonames", "1.0", "1.0")
    out = []
    for i in range(n):
        srid, _ = svc.record_source_record(
            run, "bench-decide", "0" * 64, f"{tag}-{i}", "geonames", "1.0",
            {"name": f"Synthetic {i}"}, "open")
        lon, lat = 100 + (i % 500) / 1000, 13 + (i // 500) / 1000
        sub = ps.submit(
            "entity_create",
            {
                "entity_class": "place",
                "source_record_id": srid,
                "attributes": {
                    "name": f"Synthetic {i}", "ascii_name": f"Synthetic {i}",
                    "country_code": "ZZ", "feature_class": "P",
                    "feature_code": "PPL", "population": i,
                    "admin1_code": "00", "timezone": "UTC",
                    "modification_date": "2026-01-01",
                    "alt_names": [f"Alt {i}"],
                },
                "geometry": {
                    "payload": {"type": "Point", "coordinates": [lon, lat]},
                    "payload_format": "geojson", "source_crs": "OGC:CRS84",
                    "axis_order": "lon_lat",
                },
                "external_ids": [{"namespace": "bench", "external_id": f"{tag}-{i}"}],
            },
            ["open"], agent_id="bench/proposer", idempotency_key=f"{tag}-{i}")
        ps.record_verdict(sub["proposal_id"], "bench-verifier", "1.0", "pass")
        out.append(sub["proposal_id"])
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=500)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    _refuse()

    from meridian.canonical.proposals import ProposalService
    from meridian.canonical.service import CanonicalService
    from meridian.db import connect, migrate

    raw = connect()
    migrate(raw)
    raw.commit()
    tag = f"bench-{time.time_ns()}"
    pids = _submit(ProposalService(raw, actor="bench"),
                   CanonicalService(raw, actor="bench"), args.n, tag)
    raw.commit()

    conn = TimedConn(raw)
    ps = ProposalService(conn, actor="bench")
    t0 = time.perf_counter()
    decisions: dict[str, int] = defaultdict(int)
    for pid in pids:
        decisions[ps.decide(pid, decided_by="bench")["decision"]] += 1
    wall = time.perf_counter() - t0
    raw.close()

    tracked = sum(v[1] for v in conn.stats.values())
    report = {
        "n": args.n,
        "decisions": dict(decisions),
        "wall_s": round(wall, 3),
        "ms_per_proposal": round(wall / args.n * 1000, 3),
        "commits": conn.stats["COMMIT"][0],
        "commit_s": round(conn.stats["COMMIT"][1], 3),
        "statements_per_proposal": round(
            sum(v[0] for k, v in conn.stats.items() if k != "COMMIT") / args.n, 2),
        "untracked_s": round(wall - tracked, 3),
        "top": [
            {"sql": k, "calls": v[0], "total_s": round(v[1], 3),
             "mean_ms": round(v[1] / v[0] * 1000, 3)}
            for k, v in sorted(conn.stats.items(), key=lambda kv: -kv[1][1])[:12]
        ],
    }
    text = json.dumps(report, indent=2)
    if args.out:
        args.out.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
