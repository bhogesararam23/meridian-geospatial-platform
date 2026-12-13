# Campaign 03 — research discovery log

Hypothesis → experiment → baseline → result → decision → limitations → follow-up.

Entries are durable; chat is not. Do not invent measurements.

## 2026-12-13 — Geographic locality affinity (no bus)

- **Hypothesis:** Assigning XYZ regions to workers by declared home footprint
  reduces cross-region artifact fetches vs round-robin.
- **Experiment:** `geo_compute.locality.plan_locality_assignments` +
  `acquire.locality_bind` unit tests with synthetic homes.
- **Baseline:** Unassigned regions require explicit fallback (documented).
- **Result:** Deterministic affinity scores (home_regions=100, bbox=50);
  unassigned list preserved.
- **Decision:** Land planning helpers; do not add Kafka/NATS/gRPC.
- **Limitations:** No live multi-region CAS traffic measured yet.
- **Follow-up:** Measure fetch locality under multi-worker DE encode when
  archive replicas exist.

## 2026-12-13 — Search incremental + federation query plan

- **Hypothesis:** Bounded upsert/delete batches and country/bbox federation
  selection avoid loading a global search index into one process.
- **Experiment:** `search.index_incremental`, `search.query_plan` unit tests.
- **Baseline:** Full generation rebuild (existing `search.index`).
- **Result:** Plans emit batches / selected generations; `executed=False`.
- **Decision:** Land planners; do not wire auto-activate.
- **Limitations:** No live PG incremental rebuild timed.
- **Follow-up:** Run against DE regional generations when PG up.

## 2026-12-13 — Client platform adoption gates

- **Hypothesis:** Explicit measured-benefit gates prevent fashion-driven
  WebGPU/WASM/Tauri rewrites of the working WebGL2 path.
- **Experiment:** `client.platform_strategy.gate_adoption` unit tests.
- **Baseline:** Existing WebGL2 renderer + decode benches.
- **Result:** WebGL2 retain allowed without new evidence; WebGPU blocked
  without evidence refs.
- **Decision:** Keep inventory; no scaffold.
- **Limitations:** No new WebGPU prototype run.
- **Follow-up:** Only if decode/jank evidence shows WebGL2 deficit.

## 2026-12-13 — Map-match algorithm bakeoff

- **Hypothesis:** QC deltas across greedy vs Viterbi payloads can be
  compared offline without crowning a production winner.
- **Experiment:** `routing.map_match_algo_plan` with fixture summaries.
- **Baseline:** Existing `map_match_qc.summarize_map_match`.
- **Result:** `winner=None` always; deltas reported.
- **Decision:** Land bakeoff planner; require regional evidence + owner
  review before router switch.
- **Limitations:** No DE GPS trace corpus in-repo.
- **Follow-up:** Owner-supplied traces under evaluation_only rights.

## 2026-12-13 — Tile release→browser verify chain

- **Hypothesis:** An ordered checklist from release pin through CAS,
  Range, cache, and decode fingerprint prevents claiming browser-ready
  tiles without evidence.
- **Experiment:** `tile.verify_chain` unit tests; `activatable` always false.
- **Baseline:** Ad-hoc spool serving checklists.
- **Result:** Required steps gate `complete`; activation stays owner-only.
- **Decision:** Land planner; do not auto-activate.
- **Limitations:** No live browser smoke executed in this segment.
- **Follow-up:** Pair with decode_bench + optional browser_smoke evidence.

## 2026-12-13 — CH readiness never production-wired

- **Hypothesis:** Explicit readiness gates prevent accidental toy-CH
  enablement in HTTP routers.
- **Experiment:** `routing.ch_readiness` with synthetic full evidence.
- **Baseline:** Toy CH research kernels + engine-batch.
- **Result:** `research_complete` can be true while `production_wired`
  stays false.
- **Decision:** Keep gate; require separate ADR for any router wire.
- **Limitations:** No DE-scale CH speedup measured here.
- **Follow-up:** Owner DE-scale bench before ADR.

## 2026-12-13 — Distributed graph + raster without planet RAM

- **Hypothesis:** XYZ-partitioned job plans keep peak memory to one region.
- **Experiment:** `geo_compute.distributed_graph` +
  `raster.distributed_compute` unit tests.
- **Baseline:** Single-process DE package / COG window plans.
- **Result:** Jobs fan out by region/kind; CH/ALT flagged non-production;
  GDAL preferred for raster execution.
- **Decision:** Land framing; no Kafka; no planet-in-RAM path.
- **Limitations:** No multi-worker wall-clock measured.
- **Follow-up:** Pair with locality + CAS placement under DE AOI.

## 2026-12-13 — User-facing search latency vs kernel benches

- **Hypothesis:** Relevance/kernel microbenches alone do not represent UX
  latency; need caller-supplied request samples.
- **Experiment:** `search.latency_eval.summarize_latencies` unit test.
- **Baseline:** Fixture MRR/hit@k evals + QueryCache micro path.
- **Result:** p50/p95/budget overruns by kind from caller samples.
- **Decision:** Land evaluator; do not invent live A/B.
- **Limitations:** No DE gateway sample capture in this segment.
- **Follow-up:** Capture samples when PG/gateway up; pair with QueryCache
  hit-rate measurement.

## 2026-12-13 � Spatial shards without planet RAM

- **Hypothesis:** Packing XYZ regions into memory-bounded shards keeps peak
  RAM proportional to max_regions_per_shard.
- **Experiment:** `geo_compute.spatial_shard` + distributed_graph shard wire
  + CLI `geo-compute plan-shards`.
- **Baseline:** Flat region enumeration (`plan_xyz_regions`).
- **Result:** Parent hierarchy links + shard packs; H3/S2 not used.
- **Decision:** Land planners; production encode stays sequential.
- **Limitations:** No multi-worker wall-clock on DE AOI.
- **Follow-up:** Pair shard plans with locality + CAS placement.

## 2026-12-13 � DLQ inventory vs infinite retry

- **Hypothesis:** Explicit quarantine/replay plans prevent silent infinite
  retries on meridian-job-v1 tickets.
- **Experiment:** `acquire.dlq_plan` + CLI `job-protocol dlq-plan`.
- **Baseline:** Protocol dead_letter status + checkpoint classification.
- **Result:** Exhausted/cancel stay quarantined; replay never auto-runs.
- **Decision:** Keep file/HTTP tickets; no Kafka/NATS/gRPC.
- **Limitations:** No live multi-worker DLQ drain measured.
- **Follow-up:** Operator runbook with owner-ack replay evidence.

## 2026-12-13 � SDK auth without minting keys

- **Hypothesis:** Documented Bearer helpers reduce misuse without inventing
  credentials or hosting an IdP.
- **Experiment:** `developer.auth_plan` + Python/TS SDK auth helpers + tests.
- **Baseline:** Gateway Bearer already required; fixtures offline.
- **Result:** Inventory + header merge; credentials_invented=false.
- **Decision:** Land helpers; keys stay out-of-band.
- **Limitations:** No live TLS handshake evidence in this segment.
- **Follow-up:** Pair with ops TLS score when endpoint up.


## 2026-12-13 � QueryCache enablement vs default TTL 0

- **Hypothesis:** Hit-rate gates prevent enabling search QueryCache TTL
  without measured samples.
- **Experiment:** `search.query_cache_metrics` unit tests.
- **Baseline:** In-process QueryCache with TTL default 0.
- **Result:** Gate requires min_samples + hit_rate + evidence_refs;
  ttl_default_remains_zero.
- **Decision:** Land metrics; do not change default TTL.
- **Limitations:** No DE gateway capture in this segment.
- **Follow-up:** Capture samples when PG/gateway up.

## 2026-12-13 � CH publish never silently production-wired

- **Hypothesis:** Explicit publish gate blocks toy-CH enablement even when
  research_complete.
- **Experiment:** `routing.ch_publish_gate` with full readiness evidence.
- **Baseline:** ch_readiness research_complete possible; production_wired false.
- **Result:** publishable and production_wired stay false always.
- **Decision:** Keep gate; require owner ADR + DE-scale speedup.
- **Limitations:** No new DE-scale CH bench here.
- **Follow-up:** Owner ADR only after measured speedup evidence.


## 2026-12-13 � Lease recovery without a bus

- **Hypothesis:** Explicit reclaim plans prevent silent stuck leases when
  workers die mid-job.
- **Experiment:** `acquire.lease_recovery` unit test with expired lease.
- **Baseline:** job_protocol mark_leased + TTL fields.
- **Result:** Expired leased/running ? requeue_pending; cancel_requested
  separate; executed=False.
- **Decision:** Land planner; no Kafka/NATS/gRPC.
- **Limitations:** No live multi-worker crash drill in this segment.
- **Follow-up:** Pair with worker_observability lease_expiry_count.

## 2026-12-13 � WASM gates keep WebGL2

- **Hypothesis:** Explicit speedup+jank+refs gates prevent fashion WASM
  scaffolds.
- **Experiment:** `client.wasm_eval` + platform_strategy fold.
- **Baseline:** WebGL2 production path + decode benches.
- **Result:** scaffold=false always; allowed only with evidence.
- **Decision:** No WASM crate; retain WebGL2.
- **Limitations:** No new decode_wasm bench run.
- **Follow-up:** Only if Worker decode evidence shows deficit.

