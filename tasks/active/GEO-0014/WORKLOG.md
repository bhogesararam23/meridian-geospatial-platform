# GEO-0014 work log

## 2026-12-14 — Campaign start (Phase 00 / 01)

**Checkpoint**
- Local HEAD = `origin/main` = `74180af98e1441572ada1120e3212d1bc719bff0`.
- `git status`: clean before Campaign 04 docs.
- CI: canonical/provider/registry/docs **success** on `74180af`.
- Rough inventory: `meridian/**/*.py` → 356 files, ~52 565 LOC (recount for #61 later).

**Docs trust**
- `docs/current/README.md` claims last verified `1528af6` — older than HEAD; use code/CI as authority.
- `ENGINEERING_STATE.md` still referenced Campaign 03 SHAs; rewritten for C04.

**Product evidence consulted**
- `docs/product/PRODUCT_ROADMAP.md` — map journey; mock gateway only.
- `benchmarks/RESULTS_M6.md` / `RESULTS_M9.md` — Delaware TIGER graph; `oneway=unknown`.
- `docs/current/ROADMAP.md` — DE routing rows exist; compose not rebuilt this audit; spool not activated.
- Open issues #10 #52 #55 #56 #57 #61 #63 #64 #66.

**Delivered this entry**
- Task packet GEO-0014.
- Phase 01 product docs under `docs/product/`.
- ENGINEERING_STATE update.

**NOT RUN**
- Live compose rebuild; pilot PostGIS queries; reachability script (next units).

## 2026-12-14 — Phase 02 stage 0 (integration skeleton)

**Added**
- `docker-compose.integration.yml` (project `meridian-integration`, PG `127.0.0.1:55434`, DB `meridian_integration_test`).
- `.env.integration.example`, `fixtures/integration/*`, `scripts/integration_bootstrap.py`.
- `.github/workflows/integration-stack.yml` (compose validate + guard tests; live stack on `workflow_dispatch` only).

**Commands**
- `python -m pytest -q -p no:cacheprovider tests/test_integration_bootstrap_guard.py` → **3 passed**.
- `docker compose -f docker-compose.integration.yml --env-file .env.integration.example config --quiet` → **exit 0**.

**NOT RUN**
- Full `docker compose up --build` live-stack job (opt-in workflow_dispatch; image build not executed here).
- Fixture GeoJSON ingest into canonical tables (bootstrap currently migrate + API key only).

**Tracking:** GitHub #85.
