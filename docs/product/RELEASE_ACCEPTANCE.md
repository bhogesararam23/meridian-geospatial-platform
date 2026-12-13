# Release acceptance criteria — Delaware MVP (Campaign 04)

**Version:** 1.0.0  
**Release label (working):** `meridian-mvp-delaware-0.1`  
**Baseline code:** ≥ `74180af` plus Campaign 04 integration gates

Thresholds are **local and evidence-based**, not global-platform fantasies.

## Geographic / data

| Criterion | Threshold | Notes |
| --- | --- | --- |
| Fixture entities (CI) | ≥ 20, ≤ 500 | Deterministic; lawful |
| Product region | Delaware AOI | See `MVP_REGION.md` |
| Entity classes in MVP UX | documented allowlist | No invented classes |
| Road graph for directions | Activated generation for DE | Unknown direction disclosed |
| Tileset | Activated for demo zooms z0–z8 or fixture equivalent | Spool candidates do not count |

## Search (product region or fixture)

| Criterion | Threshold | Notes |
| --- | --- | --- |
| p95 search latency (fixture stack) | ≤ 500 ms @ concurrency 1 | Measure in integration job |
| Hit@1 on **fixture** queries | ≥ 0.9 | Fixture ground truth only |
| Independent eval | tracked separately (#52) | Not a blocker for 0.1 if disclosed |

## Routing

| Criterion | Threshold | Notes |
| --- | --- | --- |
| Wilmington→Dover-class route (or fixture A→B) | succeeds | Warnings present |
| Directionality disclosure | visible in UI | Mandatory |
| Alternatives | optional if API returns | No invention |

## API / browser

| Criterion | Threshold | Notes |
| --- | --- | --- |
| Integration e2e | all critical journey checks PASS | Real gateway |
| Console pageerrors | 0 | Ignore known SwiftShader noise |
| Auth | publishable key works; operator key refused in browser config | #14 |
| Rate limit / error envelope | documented shape | #8 #9 |

## Ops

| Criterion | Threshold | Notes |
| --- | --- | --- |
| Compose health | all required services healthy | Integration file |
| Migrations | applied cleanly on empty DB | |
| Secrets | placeholder/weak refused | #19 |
| Pilot DB | never used by CI | port isolation |

## Explicit non-criteria for 0.1

- Worldwide coverage.
- Independent multilingual MRR targets.
- Native Rust/Go binaries in image (decision in #63 may lag 0.1).
- PITR/TLS complete (track as follow-on; do not claim).
