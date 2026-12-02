# ADR-0003 — Bitemporal modelling for geographic claims

- **Status:** proposed
- **Date:** 2026-12-02
- **Decision owner:** Meridian architecture (GEO-0001)
- **Related tasks:** GEO-0001; depends on ADR-0001

## Context

Geographic facts change: boundaries are redrawn, roads realign, POIs close and reopen. Sources also disagree, and Meridian's own beliefs change as new evidence arrives. "What is true now" and "what did we believe last year" are different questions, and "when was it true in the world" is a third axis.

## Requirements and constraints

- Answer "as of world-date D" (historical truth) and "as Meridian believed at time T" (audit/reproducibility) independently.
- Support fuzzy valid time (most geographic facts are known only to month/year/decade).
- Append-only storage; no in-place mutation of claims.
- Queryable at scale without full table scans per entity.

## Options considered

### Option A — Bitemporal: `valid_time` + `transaction_time` ranges on assertions/representations/relationships/observations
Standard bitemporal model (Snodgrass lineage). Full historical fidelity; supports correction-without-rewrite (a wrong claim stays visible as "believed between T1 and T2").

### Option B — Valid-time only + event sourcing (change log replay)
Simpler storage; transaction history recoverable by replaying events, but ad-hoc "as believed at T" queries require replay — expensive and complex at scale.

### Option C — Snapshot versioning only (release-per-date)
Simple and reproducible for releases, but cannot represent intra-release corrections or per-claim provenance through time; disputes invisible.

## Decision

Proposed: Option A. Every time-varying *claim-bearing* record (assertion, representation, relationship) carries `valid_from/valid_to` (fuzzy precision allowed) and `recorded_at/superseded_at`. Observations carry `observed_at` + optional claimed valid range and are immutable (not superseded); SourceRecords carry no time axes; ChangeEvents carry `occurred_at` only. Canonical "current" is a derived view (`superseded_at IS NULL` + valid-time contains query date). Implementation via Postgres `tstzrange`/`daterange` + exclusion constraints is a candidate, not binding.

## Rationale

Only Option A satisfies both audit dimensions natively. The cost — roughly 2× temporal columns and more complex queries — is acceptable because reads go through maintained views and the model directly enables dispute preservation (two sources asserting different valid-times coexist).

## Consequences
- Positive: full audit trail; corrections are new records; "as-of" queries are first-class; supports the publication-manifest reproducibility requirement.
- Trade-offs: storage growth (mitigate: archive superseded transaction-time ranges to Parquet cold storage after N releases); query complexity (mitigate: current-view materialization).
- Migration/compatibility: schema must be bitemporal from day one — retrofitting is very expensive; this is why the ADR exists pre-implementation.
- Security/licensing/operations: superseded claims still carry licence lineage — domain filtering must apply to historical queries too.

## Validation plan

- Prototype bitemporal queries on synthetic boundary-change scenario (entity valid 1900–1950 per source A, 1945–present per source B, Meridian belief changed 2026-01-01).
- Measure query cost of "current view" vs raw tables at 10⁶-claim scale.

## Revisit conditions

- A target workload proves transaction-time queries unnecessary (unlikely — audit is core).
- Postgres temporal implementation hits correctness/performance walls → evaluate dedicated temporal store or adjust encoding (model unchanged).
