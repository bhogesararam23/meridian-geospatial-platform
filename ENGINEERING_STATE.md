# Engineering state

**Updated:** 2026-12-14 (Campaign 04 start).

**Branch:** `main` @ `74180af98e1441572ada1120e3212d1bc719bff0` (matches `origin/main`).

**CI at HEAD:** `canonical-quality`, `provider-quality`, `registry-quality`, `documentation-quality` all **success** on `74180af` (runs starting 2026-12-13T20:18:30Z).

**Working tree:** clean at Campaign 04 start (no uncommitted product work). Local leftover branches `fix/10-*`…`fix/59-*` exist from LANE_A; remotes for those were deleted. Stale remotes remain: `fix/5`, `fix/27`, `fix/41`, `fix/65`, `fix/68`, task/docs branches (CLEANUP / later hygiene).

**Active campaign:** **GEO-0014 / Campaign 04** — productization, consolidation, real-stack validation. Packet: `tasks/active/GEO-0014/`.

**Open high-priority residuals from Campaign 03 / QA:**
- #10 gateway pool / off-loop DB (PR #84 closed after 2 CI attempts; not on main).
- #61 unreachable modules (recalculate — do not trust “200 / 16k”).
- #63 native promote/sunset.
- #52 independent search/geocode/ER eval.
- #55 tile rejection aggregation.
- #56/#57 admission + SSRF index fetch.
- #17–#20 / #23 packaging + deploy + integration CI.
- #64 commit/task hygiene — packets GEO-C02 (#135) / GEO-C03 (#136); process doc `docs/process/COMMIT_AND_TASK_HYGIENE.md` (warn-only CI; no history rewrite).
- #66 SECURITY.md vs private reporting (owner setting).

## Do not repeat

- No root LICENSE / no spool activation / no pilot truncate / no volume deletes.
- No MVT cross-lang byte-parity claims; no production flag enablement without review.
- No `.mrgbin` / `.mralt` binary commits; no inventing a root software licence.
- No full repository re-audit after compaction — resume from this file + GEO-0014.
- Haversine FFI / PyO3 NDVI / mrgbin memmap deferred; H3/C++/Tauri/WASM/WebGPU not scaffolded.
- Do not activate 1.2/1.3 spool without owner steps.
- Rebuild stale `meridian-acquire.exe` after Go source changes (**0.1.22**).
- Spool rebuild must pin pilot PostGIS **55432** — and **restore** env after tests.
- Do not migrate tile simplify off Shapely/GEOS — Rust RDP measured **slower** (0.74×).
- Do not replace coverage XYZ cells with H3/S2/geohash without measured evidence.
- When recreating deploy tile, unset host `MERIDIAN_PG_DB`.
- Terrain/… research-only; COG/snap stay GDAL/planar; reproject prefer GDAL.
- Do not silently unify search R vs routing R (ADR-0017 **proposed**).
- Do not invent road directionality / accessibility / DEM / sidewalks / default speeds.
- Do not map OSM into open product (evaluation_only).
- TLS/PITR/supply-chain: config/lockfiles alone ≠ complete — use `ops.recovery_evidence` / tls_handshake_drill / pitr_drill.
- Lab registry native ALT entries must stay **optional**.
- meridian_test / PG connect can hang — kill and mark NOT RUN; do not block.
- Importing `tests.db_util` calls `pg_available()` at import — prefer isolated tests without it.
- 1.3 serving checklist dry only unless port=55432.
- Tile parallel / regional encode plans are research-only — production encode stays sequential.
- `MERIDIAN_PG_BUDGET` default off — connection_pool_drill never enables it.
- Drain middleware: `/health` and `/metrics` exempt from 503.
- Toy CH is research-only — not wired into router.
- Spatial subscriptions / worker-registry / job-protocol / distributed schedule are file records only — no Kafka/NATS/gRPC.
- Full `tests.test_python_sdk` can hang on PG — use isolated smoke or CI.
- HPMS / USGS NTD / BTS NTAD / second-source eval is **not_admitted**; USGS NTD HERE lineage quarantine.
- Never map `unknown` → asserted `no` (directionality / access completeness / admission_rules).
- Acquire scheduler/worker-loop/scheduled_go never bypasses Python dataset authorization.
- Renderer residencyReport / tile window / fingerprintDecodedTile / prefetch plans are CPU hints — not RSS/GPU/screenshots.
- Soft-mode rights_review_checklist never auto-admits; soft_mode_gate never sets production_ready.
- Production `MERIDIAN_RATELIMIT_RESERVE` default stays **1**.
- Go drain (0.1.20+) rejects; **0.1.21** rate_limited; **0.1.22** job_protocol parse.
- offline-nav `verify_package_structure` is **opt-in**.
- Sparse fixtures are hand-built test graphs — not production coverage.
- CAS integrity evidence requires sample_ok=true — inventory alone insufficient.
- Search relevance/autocomplete/reverse/multilingual/entity/admin eval are fixture MRR/hit@k only — not live A/B.
- geo_compute region plans cap `max_regions` — never materialize a planet tile list / global-in-RAM.
- Incremental / locality / fingerprint plans do not invent dirty regions or digests.
- Tile plans (Range/CDN/deterministic/incremental-regional/CAS verify) never activate tilesets.
- Artifact replication / cas_replication_gate / locality schedule never copy remote blobs.
- Hierarchical / CH / ALT / TD / offline / bakeoff / soft-mode / turn / graph_partition / directionality / access gates never enable production routers without ADR.
- QueryCache is in-process only; TTL default **0**.
- SDK / fixture / local_test_env / api negotiate never invent live API results or hosted sandboxes.
- Client desktop/mobile/WebGPU/WASM gates never rewrite WebGL2 without measured evidence.
- Deploy / DR / observability / failure / storage / TLS / PITR / connection-pool drills need live evidence; config alone ≠ complete.
- native_* plans never adopt SIMD/C++/PROJ or invent op results.
- vegetation / cog / terrain mosaic / reproject benchmark never invent pixels/licences/speedups; prefer GDAL.
- developer auth/rate_limit never invent keys or raise reserve.
- Campaign 04: do not create more `executed: false` plan modules; consolidate or dispose (#61).
- Never touch pilot DB `meridian` on port **55432** from agent test automation; use `*_test` DBs only.

## Recently verified (checkpoint)

- LANE_A gateway QA (2026-12-13): #6 #7 #8 #9 #11 #12 #13 #14 #59 #67 merged; #10 left OPEN (PR #84 closed).
- `meridian/*.py` inventory at start of C04: **356** modules, **~52.6k** LOC (recount for #61; not “dead code”).
- Docs `docs/current/README.md` last verified against older commit `1528af6` — treat as stale relative to `74180af`.

## Active next (Campaign 04)

1. GEO-0014 Phase 01 product specs (capability matrix, MVP region, journey, acceptance).
2. Real-stack integration compose + tiny fixture + CI (Phase 02) — highest product priority.
3. Recalculate reachability (#61) before mass deletion.
4. Finish gateway pool (#10) with non-mock pool unit stub.
5. Independent search eval (#52) — separate from circular golden.
6. Native promote/sunset ADR (#63).
7. Packaging wheel smoke (#17) + container hardening (#18–#20).
8. Tile rejection aggregation (#55).
9. Admission evidence timestamps (#56) + SSRF index fetch (#57).
10. PITR + TLS live drills (evidence files, not plans).
11. Release manifest + verify CLI.
12. Keep discovering integration gaps from the running journey — not new plan stubs.
