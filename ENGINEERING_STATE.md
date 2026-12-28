# Engineering state

**Updated:** 2026-12-28 (GEO-0015 continuation).

**Branch:** `main` @ `da7ea42cba7f5671f2e11bae1bdd796142cc80ef` (map start without raster). Later docs commits may follow.

**CI:** every listed run on `6a667f1` succeeded, including `canonical-quality`, `renderer-quality`, and `ci-gate`. On `da7ea42` every listed run succeeded except `canonical-quality`, which the next push cancelled.

**Working tree:** operator evidence under gitignored `data/local/geo0015-nl/`, `data/local/geo0015-gr/`, `data/local/geo0015-jp/`, `data/local/geo0015-eg/`, `data/local/geo0015-ua/`, `data/local/geo0015-sa/`, `data/local/geo0015-kr/`, and the matching `il`, `th`, `tw`, and `vn` folders. Do not commit dumps, packages, or API keys.

**Active campaign:** **GEO-0015 / Campaign 05** — regional expansion, coverage maturity, trustworthy distribution. Packet: `tasks/active/GEO-0015/`. Campaign is **not** complete.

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

## Active next (Campaign 05)

1. Keep GEO-0015 open: bounded BGT pand ingest is measured on `meridian_nl_e2e`; GeoNames `GR.zip` / `JP.zip` / `EG.zip` / `UA.zip` / `SA.zip` / `KR.zip` / `IL.zip` / `TW.zip` / `VN.zip` are measured on separate e2e DBs; independent v2 now includes Hangul, Thai, Hebrew, Taipei, and Hanoi cases; `TH.zip` (264,777 places) is measured on `meridian_th_e2e`; whether tiles should thin places at low zooms is undecided; nationwide BGT is a volume decision; BAG stays quarantined; Maryland ingest only after hashed admission. Do not invent kana aliases that the acquired GeoNames dumps do not contain.
2. Do not invent admin names for GeoNames `admin1=00` or missing codes.
3. Independent eval stays separate from training and circular regression fixtures.
4. Owner legal L1–L12 and independent review remain gated.
5. Never touch pilot DB `meridian` on port **55432**; NL operator work uses `55435` / `meridian_nl_e2e`; pytest uses `meridian_test`.
