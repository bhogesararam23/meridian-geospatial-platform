# ADR-0009 — Self-hosted model inference for production agents

- **Status:** proposed
- **Date:** 2026-12-02
- **Decision owner:** Meridian architecture (GEO-0001)
- **Related tasks:** GEO-0001; AUTONOMOUS_DATA_OPERATIONS.md §3; roadmap M3

## Context

Agreed strategy: production inference is self-hosted, with no mandatory dependency on proprietary hosted-AI APIs. This is an independence and operational-cost requirement, not yet a validated capability claim — open-weight models must be benchmarked against golden geographic fixtures before roles are assigned.

## Requirements and constraints

- No runtime dependency on external AI APIs for canonical pipeline operation.
- Deterministic code preferred wherever possible; models only where judgement is required.
- Model identity/version/prompt recorded on every output.
- Graceful degradation: low confidence → quarantine, never fabrication.
- Hardware cost must be plausible for the project stage (start small, scale with evidence).

## Options considered

### Option A — Self-hosted open-weight models (Llama/Qwen/Mistral-class) via local inference (vLLM/Ollama/llama.cpp-class serving), role-tiered by capability
Full independence; capex/opex on own hardware; model choice benchmarked per role.

### Option B — Hybrid: self-hosted primary + optional hosted fallback
Violates strict independence if fallback becomes load-bearing; acceptable only as explicitly non-authoritative assist — complicates the trust model.

### Option C — Deterministic-only pipeline (no LLM agents)
Maximum reproducibility but cannot cover judgement tasks (schema mapping ambiguity, entity matching evidence synthesis, research/enrichment) that the autonomous model requires — insufficient alone.

## Decision

Proposed: Option A with a capability-tiered model strategy. Every agent role defaults to deterministic code; model use requires documented justification per role. Model selection is an M3 benchmark outcome, not an assumption.

## Rationale

Only Option A satisfies the independence constraint while retaining the judgement capacity the operating model needs. Option C remains the fallback for any role where models prove inadequate — roles degrade to deterministic+quarantine rather than to hosted APIs.

## Consequences
- Positive: independence; predictable marginal cost; data never leaves infrastructure (privacy/licensing hygiene); model versioning under Meridian's control.
- Trade-offs: model quality may lag frontier hosted models — mitigated by verification gates and quarantine; GPU capex; ops burden of model serving.
- Migration/compatibility: model IDs are recorded per run, so model upgrades are auditable changes, not silent drift.
- Security/licensing/operations: open-weight licences must be recorded per model (some have use restrictions); model weights stored like other dependencies with checksum/provenance.

## Validation plan

- M3 benchmark: candidate open-weight models vs golden fixtures for extraction, matching, verification roles; measure accuracy, calibration, cost/latency.
- Chaos test: model endpoint failure mid-workflow → correct retry/quarantine behaviour.

## Revisit conditions

- Open-weight models demonstrably cannot meet quality gates for a required role after fine-tuning effort → re-scope role or revisit strategy with explicit project decision (not silent hosted-API adoption).
- A self-hosted frontier-class open model changes the calculus (capability leap).
