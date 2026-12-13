# Engineering state

**Updated:** 2026-12-13.

**Branch:** `main`.

**HEAD:** `f3d5096e5a0e7bc4a5f11e6257bb4a25ba0ba991` on `origin/main` when written. Prefer `git rev-parse HEAD`.

**Campaign start:** `71b6976`. About **37 commits** landed on `main` this campaign (`git log --oneline 71b6976..HEAD`).

## Do not repeat

- Do not add a root `LICENSE` / activate spool / truncate pilot / delete volumes.
- Do not re-implement work already on `main` since `71b6976`.
- Do not claim MVT byte parity or full DE edge_route parity.
- Do not enable `MERIDIAN_ROUTING_FROM_PACKAGE` in production without reviewing Δ (max 19.8 m on 6 DE OD pairs).
- Do not move licence/policy into the Go acquire worker.

## Landed this campaign (summary)

- Content-addressed routing packages + Delaware publish + opt-in serve path.
- PROPOSED language/target architecture docs + migration ledger.
- Rust `meridian-geo`: haversine (~40×), Dijkstra (~23×), MVT bench (~227× throughput), `edge_route` (oneway/fastest/turns).
- Go `meridian-hash` + `meridian-acquire` (local + HTTPS) + Python bridge.
- Rate-limit reserve (default 1; multi-worker OK at 8).
- Parity/benches under `benchmarks/results/*2026-12-13.json`.

## Active next

| Id | Next |
| --- | --- |
| Rust `edge_route` | DE package parity harness |
| Go acquire | Wire bridge into workflow stage (opt-in) |
| MVT | Deterministic byte parity design |
| Spool / LICENSE | Leave blocked |

## Next 15

1. DE package → edge_route parity harness.
2. Opt-in workflow stage calling `go_worker.publish_local_file`.
3. MVT deterministic parity design.
4. Do not activate spool.
5. OSM evaluation-only.
6. No root LICENSE.
7. Sync ARCHITECTURE SHA to HEAD.
8. No release tag.
9. Re-read this file after compaction; skip full repo re-audit.
10. Prefer measured bottlenecks.
11. C++ only after Rust fails written bar.
12. LANGUAGE_STRATEGY stays PROPOSED.
13. Wire edge_route into services only after DE parity.
14. Profile search for haversine FFI need.
15. Continue.
