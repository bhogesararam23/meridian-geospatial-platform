# Engineering state

**Updated:** 2026-12-13.

**Branch:** `main`.

**HEAD:** prefer `git rev-parse HEAD` (campaign past `71b6976`, 50+ commits).

## Do not repeat

- No root `LICENSE` / no spool activation / no pilot truncate / no volume deletes.
- Do not claim MVT **byte** parity (structural y-flip parity is true).
- Do not enable `MERIDIAN_ROUTING_FROM_PACKAGE` or `MERIDIAN_ACQUIRE_USE_GO` in production without review.
- Do not move licence/policy into Go acquire.
- Do not commit `.mrgbin` blobs (derived under `data/artifacts/`).

## Recently verified

- MVT structural y-flip parity; Go acquire opt-in + SSRF host guard.
- MRGBIN01 + edge-route-bin; DE 6 OD corridor Δ=0; Python shortest turn_penalty fixed.
- `edge-route-bin-server` multi-query keep-alive (tests green). DE restrictions count = 0.

## Active next

1. Warm-server DE corridor microbench (load once vs per-query).
2. Go DNS-pinning TOCTOU parity.
3. MVT production y-convention decision.
4. Optional rate-limit reserve production review.
5. Coverage measure-then-Rust.
6. Leave spool/LICENSE blocked.
7. Continue after compaction — skip full re-audit.
