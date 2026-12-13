# Engineering state

**Updated:** 2026-12-13.

**Branch:** `main`.

**HEAD:** `ef95c8486d22a4ca15763a4ca887d5e8ab76fa06` on `origin/main` when written. Prefer `git rev-parse HEAD`.

**Working tree:** clean after this commit.

## Do not repeat

- Do not add a root `LICENSE`.
- Do not activate `rel-m5-pilot-01-spool-webmerc`.
- Do not run `truncate_canonical` against pilot `meridian` on 55432.
- Do not delete Docker volumes.
- Do not treat 114,631 entities as the local pilot (51,246).
- Do not re-implement landed campaign work (see `git log 71b6976..HEAD`).
- Do not store routing graphs in JSONB.
- Do not claim MVT byte parity.
- Do not enable `MERIDIAN_ROUTING_FROM_PACKAGE` in production without reviewing snap/route deltas (snap same-edge looks good; route Δ was 13.6 m on one DE OD pair).

## Active workstreams

| Id | State | Next |
| --- | --- | --- |
| Package serve path | opt-in on `main` | Broader snap/route parity matrix |
| Rust A* edge-fraction | not started | Parity vs `RoutingGraph.route` |
| MVT deterministic parity | research throughput only | Spec command-stream identity |
| Go acquire HTTP | local-file only | Policy ticket + GET |
| Spool / LICENSE | blocked | Leave |

## Next 15

1. Broader DE snap/route parity matrix (more OD pairs).
2. Rust edge-fraction A*.
3. MVT deterministic parity design.
4. Go acquire HTTP + Python policy.
5. Profile search ranking for haversine hot path.
6. Do not activate spool.
7. OSM evaluation-only fail-closed.
8. No root LICENSE.
9. Update current ARCHITECTURE verified SHA.
10. No release tag.
11. Re-read after compaction.
12. Prefer measured bottlenecks.
13. C++ only after Rust+bindings fail a written bar.
14. LANGUAGE_STRATEGY stays PROPOSED until ADR.
15. Continue.
