# Autonomous Data Operations

**Status:** Baseline (GEO-0001), extended M3 (GEO-0005). Workflow orchestration decided in ADR-0007 (accepted — Postgres-backed queue); self-hosted inference remains `proposed` (ADR-0009).
**Scope:** how *production* agents operate Meridian's geographic data pipelines. Development agents (external coding tools) are governed by `AGENT_OPERATING_PROTOCOL.md` — a different environment with different constraints. The two must not be conflated.

## 1. Roles

Production agents are self-hosted, versioned, and accountable. Roles (responsibilities, not model vendors):

| Role | Responsibility | Write scope |
|---|---|---|
| Discovery agent | Find candidate sources, profile datasets | Source registry proposals only |
| Rights agent | Classify licences, flag ambiguities | Rights metadata proposals only — quarantine is a *proposal* decided by policy, never a direct write |
| Acquisition agent | Retrieve snapshots, checksum, store | Immutable archive (write-once) |
| Extraction agent | Parse formats → staging records | Staging schema only |
| Normalization agent | Map source schema → canonical candidates | Assertion candidates |
| Identity agent | Blocking, scoring, match proposals | Relationship proposals |
| Enrichment agent | External lookups, derived attributes | Observation/assertion proposals |
| Verification agent | Independent evidence check of proposals | Verdicts only — never edits proposals |
| Adversarial agent | Attack proposals: find counter-evidence | Verdicts only |
| Quality agent | Deterministic + model-assisted quality scoring | QualityAssessment proposals (canonical write only via pipeline) |
| Publication agent | Assemble manifests, cut releases | Manifest/release proposals; release activation only via policy gate |
| Monitor agent | Detect staleness, upstream changes, drift | Alert/change proposals |

**Hard rule:** no agent role has direct write access to canonical production tables. All canonical mutation flows through the proposal pipeline (§4). Archive writes are append-only and content-addressed — agents cannot overwrite or delete snapshots.

## 2. Durable workflow orchestration

- **Decided (GEO-0005, ADR-0007):** Postgres-backed queue (`meridian/workflow/`) — `SKIP LOCKED` claims, worker leases + heartbeats, bounded retries with exponential backoff and jitter, permanent/retryable failure classification, `stage_attempts` audit, dead-letter via quarantine records. Chosen over Temporal: same durability domain as the canonical store, zero new infrastructure, batch stage-graph workload does not need Temporal's timers/signals. At-least-once delivery with idempotent stage effects; no exactly-once claims.
- Every pipeline stage is a workflow with: deterministic idempotency keys, bounded retries with backoff, dead-letter/quarantine path, heartbeat, and full input/output recording.
- Workflows must tolerate: model failures (retry with different model where policy allows), interrupted jobs (resume from last completed activity), duplicated execution (idempotent activities keyed on content hashes), and contradictory agent outputs (§5).

## 3. Self-hosted inference

- Production target: self-hosted open-weight models (candidates evaluated at M3: e.g., Llama/Qwen/Mistral-class instruct models fine-tuned or prompted for structured extraction; embedding models for blocking). **No mandatory dependency on hosted AI APIs** — this is agreed strategy, not yet a validated capability claim.
- Model identity is recorded on every agent output: model ID, version/quantization, prompt/template version, decoding params, run ID.
- Capability tiers: small local models for high-volume classification/extraction; larger local models (or small clusters) for reconciliation judgement; deterministic code for anything mechanically checkable. LLM use is justified only where determinism is impossible — the default is code.
- Cost/latency budgets per pipeline stage are set at M3; agents must degrade gracefully (quarantine rather than fabricate when confidence is low).

## 4. Proposal-based canonical updates

```
agent output ──▶ Proposal {type, subject_refs, payload, evidence[],
                           agent_id, model_version, confidence, cost}
                     │
        ┌────────────┼─────────────────────┐
        ▼            ▼                     ▼
  Schema/rights  Deterministic        Independent
  validation     validators           verification
  (structure,    (CRS, topology,      (different model family
   licence       licence domain,       or deterministic re-derivation
   domain,       geometry validity,    + source re-check)
   JSON schema)  referential integrity)
        │            │                     │
        └────────────┴──────────┬──────────┘
                                ▼
                    Policy engine decision:
                    accept | reject | retry | quarantine
                                │
                    accepted ──▶ ChangeEvent + immutable version
                    quarantined ─▶ quarantine store (resolved by
                                    policy re-evaluation or agent
                                    re-verification; never auto-publish;
                                    routine human review is NOT a step)
```

- Proposals are immutable once submitted; verification agents produce separate verdict records, never mutate proposals.
- Idempotency: proposal dedup key = hash(type, subject, payload, evidence-set). Re-running a stage must not duplicate canonical effects.
- Every accept/reject/quarantine decision records the policy rule version invoked — decisions are reproducible.

## 5. Independent verification and correlated-error control

- **Verification must be independent in method, not just in agent instance.** Prefer: (a) deterministic re-derivation (recompute geometry checksums, re-run validators), (b) a *different model family* re-checking evidence (diversity reduces correlated hallucination), (c) direct source re-fetch for factual claims.
- Agreement of N agents is **not** evidence of truth — correlated training data produces correlated errors. The protocol requires at least one non-model check (deterministic validation or primary-source re-read) for any canonical mutation above the feature-class risk threshold.
- Adversarial review is mandatory for: merges/splits of entities, boundary changes, licence-domain crossings, and any publication-affecting decision. The adversarial agent's explicit goal is to find disqualifying evidence, not to confirm.
- Verification verdicts carry the same evidence requirements as proposals: a verdict of "verified" without cited evidence is itself rejected by policy.

## 6. Failure handling

| Failure | Handling |
|---|---|
| Model timeout/error | Retry w/ backoff → alternate allowed model → quarantine stage output |
| Job crash mid-activity | Temporal-style resume; activities idempotent |
| Contradictory agent outputs | Both preserved as competing proposals; policy threshold or quarantine; never last-write-wins |
| Schema drift upstream | Adapter version bump + regression fixtures; old extraction runs preserved |
| Licence ambiguity discovered post-ingest | Records re-tagged to quarantine domain; publication manifests regenerated; affected releases flagged |
| Bad release published | Manifest-pinned rollback: previous release remains immutable and re-activatable |
| Poisoned/malicious dataset | Parser sandbox limits; content never executed; checksum-pinned snapshots enable forensic replay |

## 7. Agent communication

- No shared mutable state between agents. Communication via versioned artifacts: proposals, verdicts, quality records, manifests — all stored in the pipeline store with schema versions.
- Inter-agent handoffs carry: task ID, input artifact IDs+checksums, expected output schema, policy version, deadline. An agent that cannot satisfy the contract fails the stage — it does not improvise.
- Cross-agent disputes escalate to quarantine, not debate.

All admission-status transitions (`candidate → accepted/quarantined/rejected/deprecated`) flow through the same proposal → validation → policy path and are recorded as ChangeEvents in the governance store. No agent — including the Rights agent — mutates admission status directly; "quarantine authority" means the authority to *propose* quarantine with evidence.

## 8. Quality gates (summary — full spec in QUALITY_AND_TESTING.md)

Publication requires: rights check pass, deterministic validation pass, independent verification pass for risk-class items, quality thresholds per region/feature-class, manifest completeness (every record's domain + attribution resolvable). Any gate failure → reject/retry/quarantine with recorded reason.

## 9. Development vs production agents

| | Development agents | Production agents |
|---|---|---|
| Who | External coding/research tools (any provider, switchable) | Self-hosted Meridian infrastructure |
| Memory | Chat context — disposable | Pipeline store — durable |
| Authority | Write code/docs on task branches | Proposals only; no canonical writes |
| Verification | Human/CI review of diffs | Deterministic + independent agent gates |
| Failure cost | Bad commit (revertible) | Bad data (quarantinable, manifest-pinned) |

## 10. Open questions

- Temporal vs lighter-weight orchestrator — prototype at M3 with a real ingestion workflow.
- Model selection for each role — benchmark at M3 on golden fixtures; record model cards.
- Whether verification agents should run on a separate hardware trust domain.
- Rate/volume budgets: max proposals/hour per role, cost ceilings.
- Quarantine resolution policy: items re-enter via policy re-evaluation (new licence evidence, new source version, or agent re-verification) or expire to `rejected` with recorded reason. **There is no routine human approval step anywhere in the pipeline.** The only human involvement contemplated is exceptional legal interpretation (licence register L1–L12) and product-level owner decisions — never per-record verification.
- Runtime autonomy constraint: production agents must not depend on hosted commercial mapping/geocoding/routing/AI APIs. All models and engines are self-hosted; externally hosted services are permitted only for permitted bulk *dataset acquisition*, never as a runtime query dependency.
