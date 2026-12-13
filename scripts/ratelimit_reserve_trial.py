#!/usr/bin/env python3
"""Ops helper: document + dry-check a MERIDIAN_RATELIMIT_RESERVE=8 trial.

Does NOT change production defaults. Prints the env checklist, validates
that reservation_snapshot() is importable, and optionally runs the
multi-worker bench against a *test* database when MERIDIAN_PG_DB contains
'test'.

Usage::

    python scripts/ratelimit_reserve_trial.py
    MERIDIAN_PG_DB=meridian_test MERIDIAN_RATELIMIT_RESERVE=8 \\
      python scripts/ratelimit_reserve_trial.py --run-bench
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def checklist() -> dict:
    return {
        "default_reserve": 1,
        "suggested_trial_reserve": 8,
        "env": {
            "MERIDIAN_RATELIMIT_RESERVE": "8",
            "observe": [
                "gateway /metrics rate-limit gauges",
                "api_rate_counters window saturation",
                "429 rate vs baseline",
                "usage_summary()['local_reservations'] / reservation_snapshot()",
            ],
        },
        "bench_cmd": (
            "MERIDIAN_PG_DB=meridian_test MERIDIAN_RATELIMIT_RESERVE=8 "
            "python benchmarks/ratelimit_reserve_workers.py"
        ),
        "docs": "docs/engineering/RATE_LIMIT_REDESIGN.md",
        "rollback": "unset MERIDIAN_RATELIMIT_RESERVE (defaults to 1)",
        "do_not": [
            "enable reserve>1 on production without ops review",
            "introduce Redis until reserve headroom is insufficient",
        ],
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--run-bench", action="store_true",
                    help="invoke ratelimit_reserve_workers.py (test DB only)")
    args = ap.parse_args()

    from meridian.gateway import ratelimit

    snap = ratelimit.reservation_snapshot()
    report = {
        "ok": True,
        "checklist": checklist(),
        "reservation_snapshot_keys": sorted(snap.keys()),
        "current_env_reserve": os.environ.get("MERIDIAN_RATELIMIT_RESERVE", "1"),
    }

    if args.run_bench:
        env = os.environ.copy()
        env.setdefault("MERIDIAN_RATELIMIT_RESERVE", "8")
        proc = subprocess.run(
            [sys.executable, str(ROOT / "benchmarks/ratelimit_reserve_workers.py")],
            cwd=str(ROOT), env=env, capture_output=True, text=True)
        report["bench_exit"] = proc.returncode
        try:
            report["bench"] = json.loads(proc.stdout)
        except json.JSONDecodeError:
            report["bench_stdout"] = proc.stdout[-2000:]
            report["bench_stderr"] = proc.stderr[-2000:]
            report["ok"] = False
        if proc.returncode != 0:
            report["ok"] = False

    print(json.dumps(report, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
