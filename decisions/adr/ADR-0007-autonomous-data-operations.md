# ADR-0007 — Autonomous data operations: proposal pipeline + durable orchestration

- **Status:** accepted
- **Scope:** orchestration binding decided at GEO-0005
- **Date:** 2026-12-02
- **Decision owner:** Meridian architecture (GEO-0001)
- **Related tasks:** GEO-0001; spec in `docs/agent-protocol/AUTONOMOUS_DATA_OPERATIONS.md`

## Context

Meridian's operating model is autonomous: production agents discover, extract, reconcile, enrich, verify, and publish geographic data without routine human record-by-record approval. The system must tolerate model failures, interrupted jobs, duplicate execution, and contradictory agent outputs, while ensuring agents cannot write canonical data directly.

## Requirements and constraints

- No agent has unrestricted canonical write access.
- Every canonical mutation is attributable (actor, model/version, evidence, policy rule).
- Workflows survive crashes and resume; activities are idempotent.
- Independent verification must not rely on agent consensus alone.
- Self-hosted inference; no mandatory hosted-AI APIs.

## Options considered

### Option A — Proposal pipeline + Temporal durable workflows
Agents emit immutable, schema-validated proposals with evidence; deterministic validators + independent verification + policy engine decide accept/reject/retry/quarantine; Temporal (or equivalent durable executor) provides retries, timers, resume, and versioning.

### Option B — Direct agent writes to staging tables + scheduled batch reconciliation
Simpler, but weakens the audit boundary, makes contradiction-handling ad hoc, and still needs an orchestrator — rejected.

### Option C — Human-in-the-loop approval for all canonical changes
Contradicts the agreed autonomous operating model and does not scale to planet-scale pipelines.

## Decision

Option A confirmed. **Orchestration: Postgres-backed durable queue**
(`meridian/workflow/`, migration 0005), not Temporal.

Evidence from the GEO-0005 prototype (`tests/test_workflow_db.py`, 11
failure-injection tests against real PostGIS):

- Recovery after worker death: lease expiry + `SKIP LOCKED` reclaim
  verified; `lease_expired` attempts audited.
- Effect-committed-but-unacked: at-least-once redelivery with
  deterministic idempotency keys deduplicates effects (verified).
- Concurrent claims: `FOR UPDATE SKIP LOCKED` gives each stage to
  exactly one worker under thread-parallel claims.
- Ordering: stages are seq-gated — later stages cannot claim until all
  earlier stages complete.
- Retries: exponential backoff + jitter, permanent vs retryable error
  classes, dead-letter after max attempts, operator `retry_stage`.
- Operational weight: zero new infrastructure — the queue lives in the
  same Postgres that already stores canonical state, so workflow state
  and domain state commit in the same durability domain.

Temporal was evaluated and rejected for now: it requires a separate
server cluster + persistence store, its Python SDK adds a heavyweight
dependency, and its advantages (long-running timers, signals, cron,
human-in-loop UX) are not yet needed — Meridian pipelines are
batch-oriented stage graphs. Revisit if workflows need sub-second timer
precision, cross-cluster workers, or >10k concurrent activities.

## Rationale

Proposal-based mutation is the only design that satisfies auditability + autonomy + contradiction tolerance simultaneously. Durable execution is required because pipelines span hours (planet-scale extraction) and must survive failures.

## Consequences
- Positive: auditable mutations; replayable pipelines; clear agent authority boundaries; quarantine is a first-class outcome.
- Trade-offs: proposal volume creates storage/processing overhead; verification doubles model cost for risk-class items; Temporal adds operational weight if adopted.
- Migration/compatibility: pipeline contracts are versioned schemas — changes are migrations, not rewrites.
- Security/licensing/operations: agents run sandboxed; model outputs are untrusted data validated like any other input; licence-domain checks are deterministic gates agents cannot override.

## Validation plan

- M3 prototype: one real source end-to-end through proposal→verify→publish; inject failures (kill worker mid-activity, duplicate activity, contradictory proposals) and verify correct outcomes.
- Measure proposal storage growth and verification cost on golden fixtures.

## Revisit conditions

- Prototype shows Temporal operational cost unjustified → adopt lighter orchestrator (model unchanged).
- Self-hosted model quality proves insufficient for a role → re-scope that role to deterministic processing or quarantine; do not relax gates.
- A formal agent-interoperability standard emerges (e.g., A2A/MCP maturity) that changes the contract design.
