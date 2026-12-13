# Engineering state

**Updated:** 2026-12-13.

**Branch:** `main`.

**HEAD:** prefer `git rev-parse HEAD` (campaign past `71b6976`).

## Do not repeat

- No root `LICENSE` / no spool activation / no pilot truncate / no volume deletes.
- Do not claim MVT **byte** parity (structural y-flip parity is true).
- Do not enable `MERIDIAN_ROUTING_FROM_PACKAGE` or `MERIDIAN_ACQUIRE_USE_GO` in production without review.
- Do not move licence/policy into Go acquire.
- Do not commit `.mrgbin` blobs (derived under `data/artifacts/`).

## Recently verified

- MVT structural parity after y-flip; Go acquire opt-in + SSRF host guard.
- Rust turn penalty on goal completion; DE local edge_route parity.
- **MRGBIN01** + `edge-route-bin`; DE 6 OD shortest corridor **max Δ 0 m** (Python `turn_penalty_s` patched to 0).

## Active next

1. Encode turn restrictions into mrgbin / Rust edge_route.
2. Keep-alive or FFI so Rust does not reload 14 MiB per query.
3. ADR/proposal: disable turn_penalty for `objective=shortest` in Python.
4. Go DNS-pinning TOCTOU parity with Python downloader.
5. MVT production y-convention decision.
6. Leave spool/LICENSE blocked.
7. Continue after compaction from this file — skip full re-audit.
