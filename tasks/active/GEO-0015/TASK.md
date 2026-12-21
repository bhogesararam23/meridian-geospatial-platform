# GEO-0015 — Campaign 05: Regional Data Expansion, Coverage Maturity & Trustworthy Data Distribution

**Status:** in_progress  
**Priority:** critical  
**Tracking issue:** [#144](https://github.com/bhogesararam23/meridian-geospatial-platform/issues/144)  
**Integration owner:** repository owner  
**Assigned agent/role:** autonomous engineering agent  
**Branch:** `main` (default development branch per `AGENTS.md` §9.1)  
**Related ADRs:** ADR-0004, ADR-0006, ADR-0007, ADR-0008, ADR-0011, ADR-0012, ADR-0013, ADR-0014, ADR-0015, ADR-0016, ADR-0019  
**Dependencies:** GEO-0014 (Campaign 04 productization & Delaware MVP baseline)

## Objective

Move Meridian from a Delaware-focused developer preview toward a multi-region geospatial platform with defensible data quality, provenance, coverage intelligence, reproducible regional distribution, and transparent product integration.

## Baseline & Campaign 04 Gate Reconciliation

Verified on `main` @ `7e1e02159f135232c966ec9bdfb387630e60c7e0` (2026-12-21):

- All 5 `main` CI workflows (`canonical-quality`, `provider-quality`, `registry-quality`, `native-go-quality`, `documentation-quality`) are **green**.
- Campaign 04 delivered: product specs (`docs/product/`), gateway pool (#10), reachability inventory (#61), wheel packaging (#17), container & nginx hardening (#18–#20), tile rejection gate (#55), SSRF index fetch (#57), raster admission & streaming memory (#29/#30), antimeridian cutting (#44), native kernel policy ADR-0019 (#63), commit hygiene (#64), docs alignment (#39), known-limitations index (#43).
- **Outstanding Campaign 04 / C05-overlapping gates reconciled first:**
  1. `.dockerignore` excluded `scripts/render_browser_config.py` copied by `Dockerfile:28` (breaks runtime image builds). Fixed in `C05-01`.
  2. Issue [#56](https://github.com/bhogesararam23/meridian-geospatial-platform/issues/56) (rule-based unit admission marked `verified` + evidence dated at use) — open (PR #101 timed out in CI). Fixed in Workstream E (`C05-03`).
  3. Issue [#52](https://github.com/bhogesararam23/meridian-geospatial-platform/issues/52) (independent non-circular search/ER evaluation) — open. Delivered in Workstream D (`C05-07`).
  4. Issue [#62](https://github.com/bhogesararam23/meridian-geospatial-platform/issues/62) (real-stack integration journey beyond mock gateway) — exercised via CI/integration once `.dockerignore` is fixed.

## Scope & Workstreams

- **Workstream A (Regional Expansion Research):** Evaluate candidates across 9 global regions (US beyond DE, Europe, India, East Asia, Southeast Asia, Oceania, South America, Africa, Middle East & Central Asia) with primary licence verification, fail-closed suitability scoring, rejected/deferred documentation, and evidence-based next-region selection.
- **Workstream B (Real Data Source Expansion):** Register verified official datasets in `source-manifests/`, build a reusable streaming OGC API Features / GeoJSON paginated acquisition adapter with SSRF/size-cap/checksum/snapshot archival, and acquire real eligible regional data.
- **Workstream C (Geographic Data Completeness):** Audit canonical entity classes, administrative hierarchy, street/address realism, stable identity, and bitemporal preservation; add justified model/schema enhancements.
- **Workstream D (Entity Resolution & Independent Eval):** 6-tier ER match classification (`exact_identity`, `strong_match`, `probable_match`, `ambiguous_match`, `distinct`, `insufficient_evidence`) without auto-merging uncertain entities + independent non-circular evaluation dataset & harness (#52).
- **Workstream E (Source Admission & Evidence Correctness):** Fix #56 — explicit `verification_status` (`rule_admitted` vs `independently_verified`), evidence observation timestamps vs decision timestamps, rule version, rationale, snapshot/licence refs, staleness/expiry, fail-closed tests.
- **Workstream F (Multi-Region Publication):** Extend `.mrregion` manifests with complete provenance/lineage/licence/coverage/temporal/compatibility metadata, safe extraction (zip-slip & decompression bomb protection), and `meridian region verify` CLI; publish & verify multi-region releases.
- **Workstream G (Coverage Intelligence):** Multi-dimensional coverage model distinguishing `exists`, `published`, `api_available`, `verified`, `incomplete`, `unavailable` across admin, entity-class, search, road, address, tile, raster, freshness, source diversity, provenance, and known gaps.
- **Workstream H–I–L–M (Search, Renderer, Public Transparency, SDKs):** Public `/v1/data/catalogue` transparency endpoint, region-aware search context, renderer coverage/provenance/multi-region UX, Python & TypeScript SDK updates + contract tests.
- **Workstream J–K–N (Freshness, Scale Benchmarks, Security & Independent Review):** Bounded snapshot-diff & stale-source warnings, repeatable memory/latency benchmarks, adversarial security fixtures, and adversarial technical + rights review.

## Constraints & Invariants

- Follow `AGENTS.md`, `ENGINEERING_STATE.md`, `docs/data/DATA_AND_LICENSING_POLICY.md`, and ADR-0008 (OSM isolation).
- Never touch operator pilot DB `meridian` on port `55432`.
- Never commit bulk datasets, binaries, or secrets to Git.
- Never fabricate coordinates, licences, test results, or coverage statistics.
- Never flip accepted/proposed ADR statuses without owner decision; never invent a root software `LICENSE`.

## Acceptance Criteria

See Campaign 05 brief §20 and `VERIFICATION_MATRIX.md` for itemized evidence-backed checkboxes.

## Work Log & Handoff

- `WORKLOG.md`
- `HANDOFF.md`
- `EXECUTION_QUEUE.md`
- `RESEARCH_REGISTER.md`
- `DATA_SOURCE_REGISTER.md`
- `VERIFICATION_MATRIX.md`
