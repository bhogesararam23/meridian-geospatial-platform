#!/usr/bin/env python3
"""M9 multilingual search evaluation against the ACTIVE regional
generations, using the source-derived golden set
(benchmarks/golden/search_m9.jsonl, see build_golden_m9.py).

Scoring (per query):
  - prefix queries use /autocomplete (hit if the expected entity is in
    the returned suggestions); all others use forward search.
  - rank = 1-based position of the expected entity in the result list
    (None if absent). hit@k, MRR reported overall and by category,
    script and region.
  - "namesake" analysis: a miss whose top result has the same folded
    display name as the expected place is counted separately (a
    same-named, more prominent place), so ambiguity is visible instead
    of being hidden or silently excused.
  - modes: `federated` (no routing hint; every active region queried)
    and `routed` (region = the golden row's region).
  - latency per call is recorded (ms) for p50/p95/p99.

Usage:
  python benchmarks/eval_search_m9.py [--out benchmarks/results/search_m9.json]
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

GOLDEN = ROOT / "benchmarks" / "golden" / "search_m9.jsonl"


def fold(s: str) -> str:
    d = unicodedata.normalize("NFKD", s or "")
    d = "".join(c for c in d if not unicodedata.combining(c))
    d = "".join(c if c.isalnum() or c.isspace() else " " for c in d.lower())
    return " ".join(d.split())


def pct(vals: list[float], p: float) -> float:
    if not vals:
        return 0.0
    v = sorted(vals)
    k = min(len(v) - 1, max(0, int(round(p / 100 * (len(v) - 1)))))
    return round(v[k], 2)


def load_golden(path: Path = GOLDEN):
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8")
            .splitlines() if line.strip()]
    meta = rows[0].pop("_meta") if "_meta" in rows[0] else {}
    return meta, [r for r in rows if "query" in r]


def summarise(rows: list[dict]) -> dict:
    n = len(rows)
    if not n:
        return {"n": 0}

    def hit(k):
        return round(sum(1 for r in rows if r["rank"] and r["rank"] <= k)
                     / n, 4)
    mrr = round(sum(1 / r["rank"] for r in rows if r["rank"]) / n, 4)
    equiv = round(sum(1 for r in rows if (r["rank"] == 1)
                      or r.get("namesake")) / n, 4)
    return {"n": n, "hit@1": hit(1), "hit@3": hit(3), "hit@10": hit(10),
            "mrr": mrr,
            # strict hit@1 plus "the top result carries the same name as
            # the expected place" (GeoNames holds duplicate features for
            # one town, e.g. a populated place and an admin seat)
            "hit@1_or_same_name": equiv,
            "namesake_misses": sum(1 for r in rows
                                   if r.get("namesake") and
                                   not (r["rank"] and r["rank"] == 1))}


def run(conn, golden: list[dict], mode: str) -> dict:
    from meridian.search.service import SearchService
    svc = SearchService(conn, actor="eval/m9")
    gid_to_eid = {r[0]: str(r[1]) for r in conn.execute(
        "SELECT external_id, entity_id FROM external_identifier_mappings"
        " WHERE namespace='geonames' AND status='confirmed'").fetchall()}
    results, lat = [], []
    for g in golden:
        eid = gid_to_eid.get(str(g["expect_geoname_id"]))
        kw = {"region": g["region"]} if mode == "routed" else {}
        t0 = time.perf_counter()
        if g["category"] == "prefix":
            resp = svc.autocomplete(g["query"], limit=8, **kw)
            items = resp.get("suggestions", [])
            ids = [str(x["entity_id"]) for x in items]
            names = [x.get("display_name") or x.get("name") for x in items]
        else:
            resp = svc.search(g["query"], limit=10, **kw)
            items = resp.get("results", [])
            ids = [str(x["entity_id"]) for x in items]
            names = [x.get("name") for x in items]
        ms = (time.perf_counter() - t0) * 1000
        lat.append(ms)
        rank = (ids.index(eid) + 1) if eid and eid in ids else None
        # prefix rows have no single expected name: never "namesake"
        namesake = bool(not rank or rank > 1) and bool(names) and \
            g["category"] != "prefix" and \
            fold(names[0]) == fold(g.get("primary") or g["query"])
        results.append({**{k: g[k] for k in ("id", "region", "category",
                                             "script", "query")},
                        "entity_found_in_corpus": eid is not None,
                        "rank": rank, "latency_ms": round(ms, 2),
                        "namesake": namesake,
                        "top": names[0] if names else None})
    dims = {}
    for dim in ("category", "script", "region"):
        dims[dim] = {v: summarise([r for r in results if r[dim] == v])
                     for v in sorted({r[dim] for r in results})}
    return {
        "mode": mode, "overall": summarise(results), "by": dims,
        "not_in_corpus": sum(1 for r in results
                             if not r["entity_found_in_corpus"]),
        "latency_ms": {"p50": pct(lat, 50), "p95": pct(lat, 95),
                       "p99": pct(lat, 99),
                       "mean": round(statistics.mean(lat), 2) if lat else 0},
        "misses": [r for r in results if not r["rank"]][:60],
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--golden", default=str(GOLDEN))
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    from meridian.db import connect
    from meridian.search import index
    conn = connect()
    meta, golden = load_golden(Path(a.golden))
    gens = index.active_generations(conn)
    out = {"golden": meta, "golden_queries": len(golden),
           "active_generations": [
               {k: (str(v) if k == "activated_at" else v)
                for k, v in g.items()} for g in gens],
           "modes": {m: run(conn, golden, m)
                     for m in ("federated", "routed")}}
    text = json.dumps(out, indent=2, ensure_ascii=False, default=str)
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(text, encoding="utf-8")
    ov = {m: out["modes"][m]["overall"] for m in out["modes"]}
    print(json.dumps(ov, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
