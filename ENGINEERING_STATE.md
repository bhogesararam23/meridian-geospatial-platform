# Engineering state

**Updated:** 2026-12-13.

**Branch:** `main` = `origin/main`.

**HEAD:** `d7da82b` — verify with `git rev-parse HEAD` (`71b6976` → **171** commits).

## Do not repeat

- No root LICENSE / no spool activation / no pilot truncate / no volume deletes.
- No MVT cross-lang byte-parity claims; no production flag enablement without review.
- No `.mrgbin` commits; no inventing a root software licence.
- No full repository re-audit after compaction — resume from this file.
- Haversine FFI / PyO3 NDVI / mrgbin memmap deferred; H3/C++/Tauri/WASM not scaffolded.
- Do not activate 1.2/1.3 spool without owner steps (decoded-equivalent only today).
- Rebuild stale `meridian-acquire.exe` after Go source changes.
- Spool rebuild must pin pilot PostGIS **55432** (not deploy 55433).

## Recently verified

- spool13 + spool13r identical sha `b33c8ed0…`; spool12↔spool13 tile payloads
  identical; vs active 459 byte ≠ / 0 decode ≠; local Range 206 OK. **Not activated.**
- Deploy compose now publishes tile `${MERIDIAN_TILE_PORT:-8787}` (recreate to apply).
- Rust bearing-aware restrictions + nodes sidecar; DE `.nodes.json` export.
- Go acquire v0.1.1 check_url/hash_file; Python bridge.
- `coverage.append_points` incremental upsert (meridian_test OK).

## Active next (15)

1. Owner decision: activate spool (decoded swap) vs rebuild active under 1.3.
2. Recreate deploy stack to pick up tile host port; browser smoke vs spool13.
3. Wire append_points into staged ingest delta path when snapshots grow.
4. Differential DE route: Rust mrgbin+nodes vs Python OfflineRoutingService.
5. Optional H3 polyfill only after licence review.
6. NDVI COG FFI only if profiled.
7. Gateway reserve=8 ops trial (default stays 1).
8. PITR / TLS drills.
9. Second road source admission.
10. LICENSE blocked.
11. Desktop/Tauri proposed-only.
12. WASM geometry prep proposed-only.
13. After compaction: resume here — skip full re-audit.
14. Do not re-enable production flags casually.
15. Do not activate spool / add root LICENSE.
