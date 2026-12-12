# Engineering state

**Updated:** 2026-12-13.

**Branch:** `main`.

**HEAD:** update this line in the same commit that lands the checkpoint. Prefer `git rev-parse HEAD`.

**Working tree:** see git status at session end.

## Do not repeat

- Do not add a root `LICENSE`. There is no copyright-holder decision. `docs/licensing/SOFTWARE.md` records the gap.
- Do not activate `rel-m5-pilot-01-spool-webmerc`. Decoded tiles match the active archive. Protobuf bytes do not.
- Do not run tests that call `truncate_canonical` against database `meridian` on port 55432.
- Do not delete Docker volumes.
- Do not treat 114,631 entities or 13.5 million GeoNames rows as the local pilot. The pilot count last measured was 51,246.
- Do not re-implement the SQL licence gate, disk tile spool, gateway connection release, coverage column-index fix, or OSM registry fail-closed check. They are on `main`.
- Do not store routing graph payloads in Postgres JSONB. Use object-store keys in `stats.package`.

## Active workstreams

| Id | State | Next concrete action |
| --- | --- | --- |
| Delaware graph artifact | **done (publish)** | Optional: teach online routing service to prefer package; keep PostGIS path |
| Language / target architecture docs | **written (PROPOSED)** | ADR only after first cross-language benchmark |
| Rust / Go toolchains | **missing on this host** | Install rustup + Go, or build in CI/container |
| Gateway rate-limit row | open | Shared-counter design that is not a per-process cache |
| Spool tileset | built, inactive | Leave inactive |
| Root software licence | blocked on owners | Do not choose one |

## Verified facts (this session)

- Active Delaware generation `8bfb4d19-fbca-460b-a47a-78735c7d1109`: 167,746 nodes / 334,879 edges.
- Published package key `routing/graph/93074ba3c727d46937b0e991b89449a257036ccd1785f9b78bcb365ee1183029.mrgpkg.json.gz` (15,495,435 bytes).
- Publish wall time ~29.9 s; offline load ~11.5 s; sample offline route ~84.5 km / ~3.6 s.
- `package.publish` tests pass on `meridian_test`.
- `rustc` / `cargo` / `go` not installed on the agent host (2026-12-13).

## Next 15 actions

1. Commit routing package publish + `get_key` + tests.
2. Commit architecture/language PROPOSED docs + ledger updates.
3. Record Delaware publish + offline route numbers in VERIFICATION_LEDGER.
4. Push and verify `origin/main` SHA.
5. Install Rust toolchain (rustup) on the engineering host or add a CI job image that has it.
6. Scaffold `native/rust/` crate with haversine/distance parity vs Python — only after rustc exists.
7. Benchmark package load vs PostGIS route on identical Wilmington→Dover coordinates; write JSON under `benchmarks/results/`.
8. Design gateway rate-limit without violating ADR-0015 shared counter.
9. Optional: `RoutingService` flag to serve from `stats.package` when present.
10. Do not activate the spool tileset.
11. Keep OSM evaluation-only fail-closed.
12. Reconcile `docs/current/ENGINES.md` / `STORAGE.md` with package publish CURRENT state.
13. Consider Go install only after a concrete acquisition-worker design note.
14. Do not publish a release tag.
15. Re-read this file after context compaction; do not re-audit the whole repo.
