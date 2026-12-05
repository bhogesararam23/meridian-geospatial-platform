#!/usr/bin/env python3
"""Render the measured tables of RESULTS_M9.md from the committed JSON
result files (so the document cannot drift from the data).
Usage: python benchmarks/render_results_m9.py > /tmp/tables.md"""
import json
from pathlib import Path

R = Path(__file__).resolve().parent / "results"


def load_table():
    d = json.loads((R / "load_m9.json").read_text())
    b = json.loads((R / "load_m9_baseline_before_retrieval_bounds.json")
                   .read_text())
    base = {(w, r["concurrency"]): r for w, rows in b["workloads"].items()
            for r in rows}
    out = ["| workload | c | req/s | p50 ms | p95 ms | p99 ms | max ms | "
           "errors | machine CPU % | PG+other CPU-s | search/tile/gateway "
           "CPU-s | req/s before |",
           "|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|---|--:|"]
    for w, rows in d["workloads"].items():
        for r in rows:
            c = r["cpu_s"]
            before = base.get((w, r["concurrency"]))
            out.append(
                f"| {w} | {r['concurrency']} | {r['rps']} | {r['p50_ms']} | "
                f"{r['p95_ms']} | {r['p99_ms']} | {r['max_ms']} | "
                f"{r['errors']} | {c['machine_util_pct']} | "
                f"{c['postgres_and_other']} | {c['search']}/{c['tile']}/"
                f"{c['gateway']} | {before['rps'] if before else '—'} |")
    return "\n".join(out)


def eval_table():
    d = json.loads((R / "search_m9.json").read_text())
    m = d["modes"]["federated"]
    out = ["| slice | n | hit@1 | hit@1 or same-name | hit@3 | hit@10 | MRR |",
           "|---|--:|--:|--:|--:|--:|--:|"]
    o = m["overall"]
    out.append(f"| **overall (federated)** | {o['n']} | {o['hit@1']} | "
               f"{o['hit@1_or_same_name']} | {o['hit@3']} | {o['hit@10']} | "
               f"{o['mrr']} |")
    o = d["modes"]["routed"]["overall"]
    out.append(f"| overall (region-routed) | {o['n']} | {o['hit@1']} | "
               f"{o['hit@1_or_same_name']} | {o['hit@3']} | {o['hit@10']} | "
               f"{o['mrr']} |")
    for dim in ("category", "script", "region"):
        for k, v in m["by"][dim].items():
            out.append(f"| {dim}={k} | {v['n']} | {v['hit@1']} | "
                       f"{v['hit@1_or_same_name']} | {v['hit@3']} | "
                       f"{v['hit@10']} | {v['mrr']} |")
    lat = m["latency_ms"]
    out.append("")
    out.append(f"In-process latency per query (federated, 1 connection): "
               f"p50 {lat['p50']} ms, p95 {lat['p95']} ms, p99 {lat['p99']} "
               f"ms, mean {lat['mean']} ms (in-process; the load table has the "
               f"HTTP numbers).")
    return "\n".join(out)


if __name__ == "__main__":
    print("## LOAD\n" + load_table() + "\n\n## EVAL\n" + eval_table())
