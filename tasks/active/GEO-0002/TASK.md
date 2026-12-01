# GEO-0002 — M1 Source Intelligence Foundation

**Status:** implemented (awaiting owner review)  
**Priority:** critical  
**Integration owner:** Devin (SWE-2 Flash Medium)  
**Assigned agent/role:** Devin, implementation agent  
**Branch:** `main` (permanent direct-main policy — no task branch)  
**Related ADRs:** ADR-0001 (evidence vs canonical), ADR-0008 (OSM licence domain); no new ADR expected unless a genuine architectural fork emerges  
**Dependencies:** GEO-0001 (merged via PR #1, merge commit `f2040f3`)

## Objective

Implement the first usable Source Intelligence Foundation: a versioned dataset-card schema, a working version-controlled source registry, and an initial batch of real, evidence-backed dataset records — per the owner's M1 directive.

## Background and observed current behaviour

GEO-0001 produced the architecture baseline (merged to `main` at `a3d0af1`). `source-manifests/` contains only a README; `schemas/` is empty; `tests/` is empty. `DATA_AND_LICENSING_POLICY.md` §3 defines required dataset-card metadata and §9 defines admission statuses (`candidate → accepted | accepted_with_restrictions | quarantined | rejected → deprecated`). No registry implementation, schema, or seed records exist.

## Scope

### In scope
- Source-intelligence conceptual model (provider / dataset / release / asset / evidence).
- Versioned JSON Schema for source-provider and dataset-card records.
- Registry layout under `source-manifests/`, extending existing conventions.
- Offline validator + registry summary tooling (Python stdlib only).
- Lifecycle model aligned to DATA_AND_LICENSING_POLICY §9.
- Automated tests (valid + adversarial fixtures).
- CI integration.
- ~8–12 real seed dataset records with traceable evidence, including independent/community sources and at least one quarantined record.
- OSM isolation preserved (OSM-derived records marked evaluation-domain only).

### Explicitly out of scope
- Ingestion engine, canonical storage, tile/render/search/routing, production infra.
- Freezing ADR-0005/0006/0007/0009 deferred decisions.
- Database-backed registry (file-based v1; migration path documented).

## Constraints and invariants

- Direct commits to `main`; small coherent commits; push + remote-SHA verify each.
- Fail-closed validation: unknown licence never becomes open; missing evidence blocks approval.
- No fabricated licences, coverage, or quality claims; unknown stays unknown.
- Offline CI only — no live fetches of dataset sites.
- Provider-neutral; no AI-vendor dependencies.

## Acceptance criteria

- [x] Source-provider/dataset/release/asset/evidence model documented.
- [x] Versioned dataset-card JSON Schema + field reference exist.
- [x] Registry validator detects duplicate IDs, broken refs, missing licence evidence, invalid lifecycle/licence states.
- [x] Tests cover valid and adversarial cases; CI runs them.
- [x] ≥8 real dataset records registered with evidence URLs + check dates; quarantined/candidate states used honestly.
- [x] Independent/community GIS sources represented where evidence permits.
- [x] OSM records confined to evaluation domain.
- [x] PROJECT_STATUS/ROADMAP/handoff consistent; local=remote `main`.

## Design note — required before implementation

- Evidence and current behaviour: see Background; policy refs DATA_AND_LICENSING_POLICY §3, §7.1, §9, §11.
- Alternatives: (a) single JSON file per dataset vs (b) provider+dataset files with embedded evidence — chose (b); (c) full JSON Schema validation via `jsonschema` lib vs hand-rolled — chose hand-rolled stdlib validator because fail-closed licence/lifecycle rules exceed JSON Schema expressiveness and zero-dependency keeps CI trivial; JSON Schema documents structure, Python enforces semantics.
- Verification strategy: `python -m unittest discover tests`; `python scripts/registry_check.py`; `python scripts/check_docs.py`.

## Implementation plan

1. Task packet + worklog (this commit).
2. `docs/data/SOURCE_INTELLIGENCE_MODEL.md` — conceptual model + lifecycle.
3. `source-manifests/schema/*.schema.json` + field reference doc.
4. `scripts/registry_check.py` — validator + summary.
5. `tests/` — unittest suite + fixtures.
6. Provider records, then dataset seed records.
7. CI workflow update; status docs; handoff.

## Work log

See `WORKLOG.md`.

## Handoff

See `HANDOFF.md`.
