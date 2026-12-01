# GEO-0001 — Complete the Architecture Foundation

**Status:** proposed  
**Priority:** critical  
**Role:** architecture researcher  
**Branch:** `task/GEO-0001-architecture-foundation`

## Objective

Produce an evidence-backed architecture baseline and identify which decisions can be accepted versus which require prototypes, legal review, or further research.

## Scope

- Canonical entity/representation/source/observation/relationship model.
- Global geometry and CRS requirements.
- Source registry, licensing, and provenance model.
- OSM isolation and controlled interoperability.
- Agent-independent task and handoff protocol.
- Storage, formats, and publication interfaces.
- Identity/lifecycle rules for the six initial feature classes.

## Out of scope

- Production code.
- Final public brand.
- Claiming global coverage or provider parity.

## Acceptance criteria

- [ ] Each subsystem has a clear responsibility and boundary.
- [ ] Major unresolved decisions compare at least two viable options.
- [ ] Binding decisions have ADRs with rationale and consequences.
- [ ] Data rights and OSM lineage controls are explicit and legal-review questions are identified.
- [ ] Six feature classes have identity and lifecycle considerations.
- [ ] Agent continuity does not depend on chat memory.
- [ ] Risks, evidence requirements, and revisit conditions are documented.
- [ ] Documents are internally consistent.

## Verification

Independent architecture review; cross-check charter, architecture, data policy, agent protocol, and ADRs; distinguish facts from assumptions and proposals.

Create a task-specific `HANDOFF.md` from the template when work begins.
