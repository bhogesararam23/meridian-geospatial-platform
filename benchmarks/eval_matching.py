#!/usr/bin/env python3
"""Run the golden entity-resolution evaluation against the dev DB.

Requires MERIDIAN_PG_* env (see .env.example). Writes raw results to
benchmarks/results/match_eval.json.

Usage: python benchmarks/eval_matching.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.db import connect  # noqa: E402
from meridian.canonical.service import CanonicalService  # noqa: E402
from meridian.match import eval as meval  # noqa: E402


def main() -> int:
    conn = connect()
    try:
        svc = CanonicalService(conn, actor="eval/match")
        svc.trusted = True
        svc.upsert_dataset("ds1", "prov1", {"title": "golden eval"})
        run_id = svc.begin_extraction("f" * 64, "ds1", "geojson", "1.0", "1.0")
        labels, entity_ids = meval.build_golden(conn, svc, run_id)
        result = meval.evaluate(conn, run_id, labels)
        out = ROOT / "benchmarks" / "results" / "match_eval.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, indent=2), encoding="utf-8")
        print(json.dumps({k: v for k, v in result.items()
                          if k != "per_record"}, indent=2))
        print(f"wrote {out}")
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
