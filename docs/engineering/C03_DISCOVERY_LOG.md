# Campaign 03 discovery log

Hypothesis → experiment → baseline → result → decision → limitations → follow-up.

## 2026-12-13 — Distributed schedule without a bus

- **Hypothesis:** Idempotency + quota + backpressure can compose into multi-worker assignment without Kafka/NATS/gRPC.
- **Experiment:** `acquire.distributed_schedule.plan_distributed_schedule` + integration test with two capability-scoped workers.
- **Baseline:** Single-host `AcquireScheduler` file leases.
- **Result:** Capability affinity and idempotency skip work; nested `plan_and_filter` accepted rows must be read from `filter.accepted`; tickets rehydrated after idempotency strip.
- **Decision:** Keep file-lease / registry model; no message bus adoption.
- **Limitations:** No live multi-host run; capacity not measured.
- **Follow-up:** Wire into worker_loop optionally behind a flag; confirm Canonical on HEAD.

## 2026-12-13 — Soft-mode / turn-restriction / graph partition gates

- **Hypothesis:** Completeness gates can advance routing maturity without inventing attributes.
- **Experiment:** `turn_restriction_gate`, `graph_partition`, `soft_mode_publish_gate`, `landmark_route_plan`.
- **Baseline:** Inventories + soft_mode_gate never production_ready.
- **Result:** Gates refuse production_wired; unknown stays unknown; landmark plans leave path/cost null.
- **Decision:** Retain evaluation_only / rights-review barriers.
- **Limitations:** No DE-scale CH/ALT measured speedup in this wave.
- **Follow-up:** Regional bakeoffs with admitted non-OSM sources when available.

## 2026-12-13 — Native geom validate + coord transform

- **Hypothesis:** Engine surface can expose validation/transform plans without SIMD/PROJ/H3.
- **Experiment:** `native_geom_validate`, `native_coord_transform`.
- **Baseline:** `native_surface` ENGINE_GROUPS.
- **Result:** validate_ring available; XYZ retained; no validity/results invented.
- **Decision:** Do not adopt PROJ/C++/H3 without measured refs.
- **Limitations:** Plans only — no meridian-geo invocation in these units.
- **Follow-up:** Pair with native_batch_plan for optional execution scheduling.

## 2026-12-13 — Search federation / index generation / geographic query

- **Hypothesis:** Regional index + admin federation can plan queries without inventing hits.
- **Experiment:** `admin_federation`, `index_generation`, `geographic_query_plan`.
- **Baseline:** `query_plan.plan_search_regions`.
- **Result:** Dirty-only incremental index jobs; admin ISO-2 select; hits_invented=false.
- **Decision:** Keep fixture eval (MRR/hit@k); no live A/B claims.
- **Limitations:** PG search load NOT RUN.
- **Follow-up:** QueryCache hit rates under DE load when PG up.

## 2026-12-13 — Hierarchical bakeoff + parallel schedule

- **Hypothesis:** CH/ALT can be scored from caller timings without inventing speedups; parallel extract can fan out via distributed schedule.
- **Experiment:** `hierarchical_bakeoff.score_hierarchical_bakeoff`; `parallel_schedule.plan_parallel_schedule`.
- **Baseline:** Research CH/ALT not production-wired; parallel_extract slot plans.
- **Result:** Winner null without equal_cost+refs; extract members assigned to capability workers; bus=None.
- **Decision:** No production wire; no Kafka/NATS/gRPC.
- **Limitations:** No new DE-scale timing measured in this wave (uses caller samples).
- **Follow-up:** Feed real DE digraph timings into bakeoff when available.
