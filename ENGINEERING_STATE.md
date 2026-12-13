# Engineering state

**Updated:** 2026-12-13.

**Branch:** `main`.

**HEAD:** `549121f30aa3f23c225d0b61bfba4b60c3ff1630` on `origin/main` when written. Prefer `git rev-parse HEAD`.

**Working tree:** clean unless a later note says otherwise.

## Do not repeat

- Do not add a root `LICENSE`.
- Do not activate `rel-m5-pilot-01-spool-webmerc`.
- Do not run `truncate_canonical` against pilot `meridian` on 55432.
- Do not delete Docker volumes.
- Do not treat 114,631 entities as the local pilot (51,246).
- Do not re-implement landed work listed in prior checkpoints (package publish, Rust kernels, Go hash, RL reserve, MVT benches).
- Do not store routing graphs in JSONB.
- Do not claim MVT byte parity — Rust `mvt` throughput is research-only until deterministic parity exists.
- Do not treat CLI+JSON timings as in-process speed.

## Active workstreams

| Id | State | Next |
| --- | --- | --- |
| Delaware package | published | `serve.route` + `MERIDIAN_ROUTING_FROM_PACKAGE` |
| Rate-limit reserve | default 1; multi-worker OK at 8 | Ops enablement decision |
| Rust haversine/Dijkstra | ~40× / ~23× | Edge-fraction A* |
| Rust MVT bench | ~227× throughput, bytes differ | Deterministic parity design |
| Go hash + acquire design | design written | Implement file-ticket worker |
| Spool / LICENSE | blocked/inactive | Leave |

## Next 15

1. Implement Go acquire file-ticket worker per `GO_ACQUIRE_WORKER_DESIGN.md`.
2. Edge-fraction A* Rust parity.
3. MVT deterministic parity plan (same command stream as Python).
4. Online serve-from-package flag.
5. Wire haversine FFI only if search ranking profiles hot.
6. Do not activate spool.
7. OSM evaluation-only stays fail-closed.
8. No root LICENSE.
9. Update `docs/current/ARCHITECTURE.md` SHA.
10. No release tag.
11. Re-read after compaction.
12. Prefer measured bottlenecks.
13. C++ only if Rust+bindings fail a written bar.
14. Keep LANGUAGE_STRATEGY PROPOSED until ADR.
15. Continue.
