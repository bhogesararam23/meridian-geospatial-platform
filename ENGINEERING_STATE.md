# Engineering state

**Updated:** 2026-12-13.

**Branch:** `main`.

**HEAD:** `5b2dcf3808982d9454203603fd0e3461777a1670` when written — prefer `git rev-parse HEAD`.

**Campaign:** `71b6976` → **50 commits** (`git log --oneline 71b6976..HEAD`).

## Do not repeat

- No root `LICENSE` / no spool activation / no pilot truncate / no volume deletes.
- Do not claim MVT **byte** parity (structural y-flip parity is true).
- Do not enable `MERIDIAN_ROUTING_FROM_PACKAGE` or `MERIDIAN_ACQUIRE_USE_GO` in production without review.
- Do not move licence/policy into Go acquire.
- Do not commit `.mrgbin` blobs (derived under `data/artifacts/`).

## Recently verified

- MVT structural y-flip parity; Go acquire opt-in + SSRF host guard.
- Rust goal-edge turn penalty; DE local + **full-graph 6 OD mrgbin corridor Δ=0**.
- Python shortest no longer mixes turn_penalty seconds (`_turn_penalty`).

## Active next (15)

1. Encode turn restrictions into mrgbin / Rust.
2. Keep-alive or FFI for Rust graph (avoid 14 MiB reload/query).
3. Go DNS-pinning TOCTOU parity with Python downloader.
4. MVT production y-convention decision before tile-worker migration.
5. Optional `MERIDIAN_RATELIMIT_RESERVE` production review.
6. Coverage aggregation measure-then-Rust decision.
7. Search ranking haversine FFI only if profiled hotspot.
8. Tile spool remains inactive until protobuf byte policy decided.
9. Second road source admission (not started).
10. PITR / TLS drills (not started).
11. Desktop/Tauri evaluation remains proposed-only.
12. WASM geometry prep remains proposed-only.
13. Update LANGUAGE_MIGRATION_LEDGER statuses after each landing.
14. Re-run corridor without turn_penalty monkeypatch (engine fixed).
15. Continue discovering work — skip full re-audit after compaction.
