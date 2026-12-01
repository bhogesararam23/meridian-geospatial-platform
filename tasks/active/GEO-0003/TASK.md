# GEO-0003 — M1 Remainder: Acquisition, Archive, Profiling, Registry Expansion

**Status:** in_progress  
**Priority:** critical  
**Integration owner:** Devin (SWE-2 Flash Medium)  
**Assigned agent/role:** Devin, implementation agent  
**Branch:** `main` (permanent direct-main policy)  
**Related ADRs:** ADR-0006 (storage, proposed — filesystem archive is prototype, not frozen), ADR-0008 (OSM domain)  
**Dependencies:** GEO-0002 (implemented on `main`)

## Objective

Complete M1: enforce JSON Schema at runtime, expand the source registry, and implement the acquisition → immutable archive → file profiling pipeline with security controls, manifests, tests, benchmarks, and CI.

## Scope

### In scope
- `jsonschema`-based Draft 2020-12 enforcement + meta-validation; keep semantic fail-closed checks.
- ~8–12 new evidence-backed dataset seeds targeting coverage gaps.
- Acquisition subsystem: eligibility policy, URL/SSRF security, streaming downloader, integrity verification, acquisition manifests.
- Immutable archive: content-addressed local backend, atomic writes, dedup, tamper-evident ledger.
- File profiler: content-aware format detection + versioned profile reports.
- CLI, end-to-end synthetic integration tests, benchmarks, docs, CI.
- Two independent adversarial reviews.

### Out of scope
- Canonical store / M2, production infra, cloud/WORM storage selection, real dataset downloads in CI.

## Acceptance criteria

- [ ] JSON Schema genuinely enforced; meta-schema + drift tests pass.
- [ ] Registry expanded with evidence-backed records; coverage report exists.
- [ ] Acquisition denies non-eligible records; SSRF/redirect/size controls tested.
- [ ] Archive dedups, detects tampering, never overwrites.
- [ ] Profiler detects formats by content; safe on malformed input.
- [ ] E2E workflow + negative scenarios pass offline.
- [ ] Benchmarks executed and documented.
- [ ] Status docs reconciled; two adversarial reviews dispositioned.

## Work log

See `WORKLOG.md`. Handoff: `HANDOFF.md`.
