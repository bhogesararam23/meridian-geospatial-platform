# Meridian — Global Geospatial Platform

> Working codename only; the public brand has not been cleared.

Meridian is an independent, open-core global geospatial platform intended to become a complete mapping provider. It aims to own its geographic data foundation, autonomous data operations, map renderer, tile infrastructure, geocoding, search, routing, navigation, developer interfaces, and public map products.

## Read in this order

0. `docs/current/README.md` — what the code does now, with measurements. If this list disagrees with that directory, follow `docs/current/`.
   `docs/public/GETTING_STARTED.md` — checks that do not need the pilot database.
   `docs/licensing/SOFTWARE.md` — there is no root software licence file.
1. `AGENTS.md` — mandatory instructions for every agent.
2. `PROJECT_STATUS.md` — current state and immediate priorities.
3. `docs/MERIDIAN_MASTER_PROJECT_REPORT_v0.1.md` — full project blueprint.
4. `docs/architecture/SYSTEM_ARCHITECTURE.md` — subsystem boundaries.
5. `docs/agent-protocol/AGENT_OPERATING_PROTOCOL.md` — agent-independent workflow.
6. `docs/quality/QUALITY_AND_TESTING.md` — definition of done.
7. `docs/data/DATA_AND_LICENSING_POLICY.md` — data rights and provenance.

## Repository rule

This repository stores software, documentation, schemas, tests, task packets, source manifests, and small lawful fixtures. Do **not** commit bulk geographic datasets, restricted data, credentials, private keys, or downloaded source archives. Store large source snapshots in controlled object storage and keep manifests/checksums in Git.

## Current stage

As of 2026-12-15: M1–M8 are delivered at developer-preview grade
(registry through public `/v1` gateway, including M6 routing and M7
raster); GEO-0011 (M9) remains in progress with partial checkpoints
merged (PR #2, PR #3). SDKs: Python (`sdks/python`, `meridian_client`)
and TypeScript (`sdks/typescript`). This paragraph is a pointer only —
live milestone and task status is in `PROJECT_STATUS.md`. Operator entry
points: `docs/architecture/PUBLIC_API.md`,
`docs/deployment/SELF_HOSTED.md`, `docs/product/PRODUCT_ROADMAP.md`.

## Core principles

- Global architecture; progressive verified coverage.
- Source-aware data with provenance, licensing, history, and uncertainty.
- OSM-derived records remain separately traceable and governed.
- Internal stable identifiers plus external source-ID mappings.
- Autonomous data operations bounded by deterministic quality and rights gates.
- No dependence on proprietary third-party mapping, routing, geocoding, or hosted-AI runtime APIs.
- Project knowledge lives in this repository, not in an agent's memory or chat history.

## Running tests

PostGIS-backed tests fail loudly by default when no scratch database is reachable (`tests/db_util.py`, #24):

- **Offline (no Postgres / Docker):** set `MERIDIAN_PG_OPTIONAL=1` (or run `./scripts/test_offline.sh` / `.\scripts\test_offline.ps1`):
  ```bash
  MERIDIAN_PG_OPTIONAL=1 python -m pytest -q -p no:cacheprovider
  ```
- **Scratch PostGIS database:** point `MERIDIAN_PG_DB` at a disposable `*_test` database (e.g. `meridian_test`) — tests truncate canonical tables and `assert_scratch_db` refuses non-`test` databases. Never point tests at the pilot database `meridian` on port `55432`.
- **CI behaviour:** `.github/workflows/canonical-quality.yml` sets `MERIDIAN_REQUIRE_DB=1` and runs `scripts/ci_assert_db_tests_ran.py` so unavailable PostGIS or silent DB test skips fail the build.

See `docs/public/GETTING_STARTED.md` and `CONTRIBUTING.md` for full setup details.
