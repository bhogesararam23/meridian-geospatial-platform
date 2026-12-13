# Engineering state

**Updated:** 2026-12-13.

**Branch:** `main`.

**HEAD:** `de583c13f9a4b284bb6d0a9943535af4b767987c` on `origin/main` when written. Prefer `git rev-parse HEAD`.

**Working tree:** clean after this commit.

## Do not repeat

- Do not add a root `LICENSE`.
- Do not activate `rel-m5-pilot-01-spool-webmerc`.
- Do not truncate pilot `meridian` on 55432 / delete Docker volumes.
- Do not re-implement campaign work since `71b6976` (~28 commits on `main`).
- Do not claim MVT byte parity or full DE edge-fraction A* parity.
- Do not enable `MERIDIAN_ROUTING_FROM_PACKAGE` in production without reviewing Δ (max 19.8 m on 6 DE OD pairs; snaps same-edge).

## Active

| Id | State | Next |
| --- | --- | --- |
| Rust `edge_route` | oneway + CLI + Python parity | speed costs; DE package parity |
| Package serve path | opt-in HTTP | leave default PostGIS |
| Go acquire | local-file | HTTP + policy |
| Spool / LICENSE | blocked | Leave |

## Evidence pointers

- `docs/architecture/LANGUAGE_STRATEGY.md` (PROPOSED)
- `docs/engineering/LANGUAGE_MIGRATION_LEDGER.md`
- `benchmarks/results/*2026-12-13.json`
- `docs/engineering/EXECUTION_JOURNAL.md`

## Next 15

1. Add `fastest` cost model to `edge_route` (road_class speeds).
2. DE package parity via edge-route CLI vs Python offline.
3. MVT deterministic parity design.
4. Go acquire HTTP fetch.
5. Do not activate spool.
6. OSM evaluation-only.
7. No root LICENSE.
8. Sync ARCHITECTURE verified SHA to HEAD.
9. No release tag.
10. Re-read after compaction — do not re-audit whole repo.
11. Prefer measured bottlenecks.
12. C++ only after Rust fails a written bar.
13. LANGUAGE_STRATEGY stays PROPOSED until ADR.
14. Wire edge_route into services only after DE parity.
15. Continue.
