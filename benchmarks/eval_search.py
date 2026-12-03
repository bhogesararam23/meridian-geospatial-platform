#!/usr/bin/env python3
"""GEO-0007 M5 golden evaluation: query -> expected entity class/name
matching against the ACTIVE search index. Reports hit@k, MRR, and
per-script coverage. Run after the pilot release + index rebuild.

Usage:
  python benchmarks/eval_search.py [--generation ID] [--detail]
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# Golden set: (query, expected_substring_in_name | None,
#             expected_country_code | None, expected_feature_type | None)
# country_code is ISO-3166-1 alpha-2 as stored on search documents.
# Every target below was verified present in the bounded pilot corpus
# (rel-m5-pilot-01, generation built 2026-12-03) — the pilot ingested
# ~2.5-3.5k-record slices per country, so well-known cities absent from
# the slice (Lyon, Berlin, München, Moskva, Bangkok, Seoul, Athens,
# Zürich, Malmö, …) are intentionally NOT asserted here. Re-verify
# against the corpus before adding queries; never assert unverified hits.
GOLDEN = [
    # latin baseline
    ("paris", "paris", "FR", None),
    ("nepal", "nepal", "NP", None),
    ("tokyo", "tokyo", "JP", None),
    ("yerevan", "yerevan", "AM", None),
    ("erevan", "erevan", "AM", None),       # exonym/alt-name form
    ("jerusalem", "jerusalem", "IL", None),
    ("kathmandu", "kathmandu", "NP", None),
    ("dhahran", "dhahran", "SA", None),
    ("erdenet", "erdenet", "MN", None),
    ("zugdidi", "zugdidi", "GE", None),
    ("zwickau", "zwickau", "DE", None),
    # native-script queries against indexed alt names
    ("नेपाल", None, "NP", None),            # Devanagari
    ("काठमांडू", None, "NP", None),          # Devanagari
    ("東京", None, "JP", None),               # kanji
    ("ירושלים", None, "IL", None),          # Hebrew
    # romanization variants
    ("tookyoo", None, "JP", None),
    ("Tōkyō", None, "JP", None),
    # structured + reverse smoke (checked separately)
]


def _hit(result: dict, name_sub: str | None, cc: str | None,
         ftype: str | None) -> bool:
    name = (result.get("name") or "").lower()
    if name_sub and name_sub.lower() not in name:
        return False
    if cc and (result.get("country_code") or "").upper() != cc:
        return False
    if ftype and result.get("feature_type") != ftype:
        return False
    return True


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--generation", default=None)
    ap.add_argument("--detail", action="store_true")
    ap.add_argument("--limit", type=int, default=10)
    args = ap.parse_args()

    from meridian.db import connect
    from meridian.search.service import SearchService

    conn = connect()
    svc = SearchService(conn)
    gid = args.generation or (svc.active_generation() or {}).get(
        "generation_id")
    if not gid:
        print("no active search index — run search_index workflow first")
        return 2
    print(f"evaluating generation {gid}")

    hits1 = hits5 = 0
    rr_sum = 0.0
    n = 0
    rows = []
    for q, name_sub, cc, ftype in GOLDEN:
        t0 = time.time()
        r = svc.search(q, generation_id=gid, limit=args.limit)
        ms = (time.time() - t0) * 1000
        results = r.get("results") or []
        rank = None
        for i, res in enumerate(results, 1):
            if _hit(res, name_sub, cc, ftype):
                rank = i
                break
        n += 1
        if rank == 1:
            hits1 += 1
        if rank and rank <= 5:
            hits5 += 1
        if rank:
            rr_sum += 1.0 / rank
        rows.append((q, rank, ms, results[0]["name"] if results else "-",
                     results[0].get("confidence") if results else "-"))
        if args.detail:
            print(f"  {q!r:24} rank={rank} {ms:6.1f}ms "
                  f"top={rows[-1][3]!r} ({rows[-1][4]})")

    print(f"\nqueries={n} hit@1={hits1}/{n} "
          f"({hits1/n:.1%}) hit@5={hits5}/{n} ({hits5/n:.1%}) "
          f"MRR={rr_sum/n:.3f}")
    if args.detail:
        missing = [q for q, rank, *_ in rows if rank is None]
        if missing:
            print("misses:", missing)
    conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
