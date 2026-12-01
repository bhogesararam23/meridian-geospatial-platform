# GEO-0001 — Complete the Architecture Foundation

**Status:** implemented (all acceptance criteria met; final adversarial review and PR merge pending)  
**Priority:** critical  
**Role:** architecture researcher  
**Branch:** `task/GEO-0001-architecture-foundation`  
**Integration owner:** TBD (single-agent task so far)
**Assigned agent/role:** Devin (SWE-2 Flash Medium), architecture research agent
**Related ADRs:** decisions/adr/ADR-0001 … ADR-0010 (created by this task)
**Dependencies:** none — this is the foundation task

> This packet was promoted from `tasks/backlog/GEO-0001-architecture-foundation.md` on 2026-12-02. The backlog version's objective, scope, and acceptance criteria are preserved below.

## Objective

Produce an evidence-backed architecture baseline and identify which decisions can be accepted versus which require prototypes, legal review, or further research.

## Background and observed current behaviour

Repository contains documentation scaffolding only (single initial commit). Five-plane architecture, entity model sketch, licensing policy draft, agent protocol, and quality policy already exist as proposed baselines. No ADRs, schemas, or code exist. This task must deepen and challenge these baselines, not merely rename them.

## Scope

### In scope
- Canonical entity/representation/source/observation/relationship model.
- Global geometry and CRS requirements.
- Source registry, licensing, and provenance model.
- OSM isolation and controlled interoperability.
- Agent-independent task and handoff protocol (verify existing; extend where gaps found).
- Storage, formats, and publication interfaces.
- Identity/lifecycle rules for the six initial feature classes.
- Research tracks A–E per the execution directive (five tracks executed; storage/formats covered by track D).
- ADRs for decisions ready to freeze or propose.

### Explicitly out of scope
- Production code.
- Final public brand.
- Claiming global coverage or provider parity.
- Bulk geographic data acquisition.
- Definitive legal conclusions (legal-review questions are identified instead).

## Constraints and invariants

- AGENTS.md is canonical. Repository is durable memory; chat is not.
- No uncommitted work discarded; commits are coherent checkpoints.
- Facts, proposals, assumptions, and unresolved questions must be labelled distinctly.
- Every material technical claim needs a primary source URL and access date.
- No production application code during this task.

## Acceptance criteria

- [x] Each subsystem has a clear responsibility and boundary. — SYSTEM_ARCHITECTURE.md §3
- [x] Major unresolved decisions compare at least two viable options. — ADR-0002…0010 each compare ≥2 options; ADR-0005 defers with fixed criteria
- [x] Binding decisions have ADRs with rationale and consequences. — ADR-0001…0010; only ADR-0001 `accepted`, ADR-0005 `deferred`, rest `proposed`
- [x] Data rights and OSM lineage controls are explicit and legal-review questions are identified. — DATA_AND_LICENSING_POLICY.md §5, §7.1, §11 (L1–L11)
- [x] Six feature classes have identity and lifecycle considerations. — CANONICAL_GEOGRAPHIC_DATA_MODEL.md §9
- [x] Agent continuity does not depend on chat memory. — research memos persisted under docs/research/memos/; handoff protocol verified
- [x] Risks, evidence requirements, and revisit conditions are documented. — ADR "Revisit conditions" + validation plans; open questions sections
- [x] Documents are internally consistent. — adversarial review findings corrected (see WORKLOG)

## Verification

Independent architecture review; cross-check charter, architecture, data policy, agent protocol, and ADRs; distinguish facts from assumptions and proposals.

## Work log

Append dated entries with exact commands and actual outcomes. See `WORKLOG.md`.

## Handoff

See `HANDOFF.md` in this directory.
