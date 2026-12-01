# Meridian — Global Geospatial Platform

> Working codename only; the public brand has not been cleared.

Meridian is an independent, open-core global geospatial platform intended to become a complete mapping provider. It aims to own its geographic data foundation, autonomous data operations, map renderer, tile infrastructure, geocoding, search, routing, navigation, developer interfaces, and public map products.

## Read in this order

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

Architecture and research. No production implementation or final technology stack is implied yet.

## Core principles

- Global architecture; progressive verified coverage.
- Source-aware data with provenance, licensing, history, and uncertainty.
- OSM-derived records remain separately traceable and governed.
- Internal stable identifiers plus external source-ID mappings.
- Autonomous data operations bounded by deterministic quality and rights gates.
- No dependence on proprietary third-party mapping, routing, geocoding, or hosted-AI runtime APIs.
- Project knowledge lives in this repository, not in an agent's memory or chat history.
