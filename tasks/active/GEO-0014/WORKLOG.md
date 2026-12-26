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

## 2026-12-25 — #145 live-stack nginx burst verification (PR #200)

**Delivered**
- `e2e/live_burst.mjs`: 200 Range requests on `/v1/tiles/integration-fixture/archive.pmtiles` through nginx `:18080`, all issued within 2 s (no 429/503, all `x-meridian-family: tiles`; honest 404 expected with no activated tileset), then 130 invalid-key requests (401s then gateway auth 429s, no nginx-zone 429s).
- `.github/workflows/integration-stack.yml`: live-stack starts `webdist web`, waits for `/healthz`, runs the burst, uploads `/tmp/live-burst.txt` on failure.
- `docker-compose.integration.yml`: integration `webdist` runs `user: "0:0"` with copy-then-render one-shot into the webroot volume (matches `docker-compose.deploy.yml`); fixes `PermissionError: '/webroot/config.js'` found by the first CI run.
- Docs/guards: `deploy/SELF_HOSTED.md` burst contract, `MVP_REGION.md` v1.2.0, guard tests in `tests/test_nginx_deploy_hardening.py`.

**Commits**
- `83dbe71` test(#145): live-stack nginx tile burst verification
- `e76b34a` fix(#145): make integration webdist write its webroot like deploy
- `62f7f58` docs(#145): record live-stack burst evidence
- `86fd1af` fix(#145): assert burst issue window rather than completion time (200 requests at concurrency 52 issued in 1279 ms; first run completed in 1776 ms, second run 2319 ms, so the assertion was moved from completion to issuance per acceptance, with a separate 10 s completion cap)

**Validation**
- Local offline: `node --check e2e/live_burst.mjs`; `python -m pytest -q tests/test_nginx_deploy_hardening.py tests/test_integration_bootstrap_guard.py tests/test_integration_load_fixture_guard.py` -> 20 passed, 1 skipped (docker daemon absent); `ruff check tests/test_nginx_deploy_hardening.py`; `python scripts/check_docs.py` -> 0 errors, 15 pre-existing warnings.
- CI (PR #200 head `86fd1af`): all checks green; `integration-stack` run `51804680215` live-stack job passed — live journey 7/7 (search p95 90 ms) and burst 9/9 (200 Range requests all issued in 1279 ms, completed in 1639 ms, max latency 535 ms, statuses `{"404":200}`, no 429/503; invalid-key `{"401":60,"429":70}` all gateway auth 429s).
- Final head `513a58a` (docs-only commit): CI run `51805110968` green; live-stack passed — journey 7/7 (search p95 86 ms), burst 9/9 (issued in 1124 ms, completed 1441 ms, max latency 481 ms, `{"404":200}`, invalid-key `{"401":60,"429":70}` all auth 429s). PR #200 squash-merged as `5f25bf2`; issue #145 closed with RESULT comment.
- NOT RUN locally: Docker compose live stack (no Docker daemon on this host); proven in GitHub Actions above.
