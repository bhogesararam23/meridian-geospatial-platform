# Engineering state

**Updated:** 2026-12-13.

**Branch:** `main`.

**HEAD:** prefer `git rev-parse HEAD` (campaign `71b6976` → ~70 commits).

## Do not repeat

- No root LICENSE / no spool activation / no pilot truncate / no volume deletes.
- No MVT byte-parity claims; no production flag enablement without review.
- No `.mrgbin` commits; no re-audit of MVT “4 features” false alarm.

## Recently verified

- Offline Rust opt-in wire + serve.py keep-alive close.
- Warm mrgbin N=30 ~15.8 rps; DE corridor Δ0; Go DNS pin.

## Active next (15)

1. Run serve-path tests against `meridian_test` scratch DB.
2. Dual-run MVT partition harness (Python vs Rust y-down).
3. Coverage SQL-first measurements.
4. Search hotspot profile before haversine FFI.
5. Larger gateway load with reserve=8.
6. Turn-restriction mrgbin encoding (when sources have them).
7. PITR / TLS drills.
8. Second road source admission.
9. Spool remains inactive.
10. LICENSE remains blocked.
11. Desktop/Tauri proposed-only.
12. WASM geometry prep proposed-only.
13. Update COMPONENT_BOUNDARIES CURRENT for rust router.
14. SBOM / REUSE inventory pass (no root licence invent).
15. Continue discovering — skip full re-audit after compaction.
