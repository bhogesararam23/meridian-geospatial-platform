# ADR-0019 — Native Rust/Go kernel promotion, sunset, and product-image policy

- **Status:** accepted
- **Scope:** policy only; does not flip ADR-0013 or LANGUAGE_STRATEGY migration targets
- **Date:** 2026-12-15
- **Decision owner:** Meridian project owner
- **Related tasks:** GitHub #63; `docs/architecture/LANGUAGE_STRATEGY.md`; `docs/engineering/LANGUAGE_MIGRATION_LEDGER.md`; `docs/engineering/NATIVE_KERNEL_DISPOSITION.md`

## Context

`native/rust/meridian-geo` and `native/go/{meridian-hash,meridian-acquire}` are
opt-in duplicates of Python paths. Callers reach them only through env flags
(`MERIDIAN_RUST_ROUTER`, `MERIDIAN_ACQUIRE_USE_GO`, and related). The shipped
application `Dockerfile` contains neither a Rust/Go toolchain nor those
binaries, so every native path is dormant in the self-hosted product image.

`LANGUAGE_STRATEGY.md` (PROPOSED) names Rust as the primary kernel language and
Go as the worker language. Without promotion and sunset criteria, the project
carries unbounded dual-implementation cost (including security-sensitive SSRF
and rate-limit logic) with no rule for when a duplicate becomes default, stays
experimental, or is deleted.

Measured evidence already recorded in the migration ledger includes cases where
Rust is slower than the Python/GEOS path (RDP ~0.74×) and cases where warm
routing is faster (~4.5×) but still opt-in. Cross-language MVT bytes are not
identical. That discipline is correct; the missing piece is governance.

## Requirements and constraints

- Product defaults remain Python services already accepted elsewhere (notably
  ADR-0013 Meridian-native routing).
- Do not silently require native binaries for `/v1` gateway, tiles, search, or
  routing in the shipped image.
- Every native component must have an explicit disposition:
  `promote | keep-opt-in | sunset`.
- Security-sensitive policy (URL/SSRF admission, redirect validation, licence
  gates) must have a single source of truth.
- Prefer a small, honest docs + CI change over shipping native toolchains now.
- "No proprietary hosted APIs" does not forbid embedding open-source engines.

## Options considered

### Option A — Ship Rust/Go binaries in the product image now (feature-flagged)

Add multi-stage builds, copy `meridian-geo` / `meridian-acquire`, document
feature flags, and keep Python as fallback.

- Advantages: makes the proposed language direction real in deploy; forces
  packaging/CI honesty.
- Disadvantages: large image/toolchain cost; no promote-ready component yet;
  dual paths still need parity forever once shipped.
- Cost/risk: high for medium severity; risks claiming production readiness the
  ledger does not support.

### Option B — Keep native kernels experimental; exclude from product image; bind promotion/sunset policy (chosen)

Record an accepted policy ADR, a per-component disposition table, Dockerfile
exclusion comments, and CI that fails if the product Dockerfile installs or
claims native kernels without an explicit promote path.

- Advantages: honest about CURRENT behaviour; bounds dual-implementation drift;
  cheap to verify; leaves a clear promote ladder.
- Disadvantages: does not deliver native performance in self-hosted deploy yet.
- Cost/risk: low; matches observed image contents.

### Option C — Reject Rust/Go direction and delete `native/`

- Advantages: removes dual-maintenance immediately.
- Disadvantages: discards measured parity/bench investment and useful research
  scaffolds without a replace plan; over-rejects relative to evidence.
- Cost/risk: high churn; rejects useful opt-in experiments.

### Build-versus-embed comparison (routing and tiles)

| Candidate | Role | Licence (upstream) | Fit vs Meridian constraints |
| --- | --- | --- | --- |
| **Meridian-native Python** (CURRENT product) | Routing graph + A*/Dijkstra; MVT/PMTiles via Python | Project software licence undecided (`docs/licensing/SOFTWARE.md`) | Fits open-domain TIGER pilot, licence-domain isolation, existing workflows (ADR-0013 / ADR-0010 path). |
| **Meridian Rust kernels** (`native/rust`) | Opt-in hot loops / research | Same project licence gap; crate deps per `Cargo.toml` | Keep-opt-in until promote criteria; not in product image. |
| **OSRM** | CH routing engine | BSD-2-Clause (Project-OSRM) | Strong fixed-profile performance; OSM-PBF oriented; weak fit for TIGER-only open-domain graphs without conversion. Remains a scale-out candidate for OSM-domain work, not a silent replace for ADR-0013. |
| **Valhalla** | Tiled graph + dynamic costing | MIT | Best feature match for multimodal OSM-domain routing; heavy C++/image footprint; not TIGER-native. Documented scale-out path in ADR-0013. |
| **GraphHopper** | Flexible costing / CH | Apache-2.0 | JVM ops cost; OSM-oriented import. |
| **Planetiler** | Global vector tile build | Apache-2.0 (code; basemap profiles mix Apache-2.0/MIT) | Architecture reference for large OSM tile builds; Meridian release-pinned MVT remains Python today. |
| **tilemaker** | OSM → MVT/MBTiles | FTWRL / project terms (check upstream LICENSE before embed) | Lightweight alternative tile builder; OSM-PBF oriented. |
| **Martin** | Tile server (MVT/PMTiles) | MIT or Apache-2.0 per upstream | Serving complement, not a Meridian encode replacement. |

Embedding an external router or tile builder behind Meridian `/v1` contracts is
allowed later if an ADR records licence, input format fit, and Delaware (or
successor) correctness evidence. It is not required to keep experimental
kernels in-tree.

## Decision

1. **Accept Rust and Go as experimental / research native directions**, not as
   the shipped product default. Production services stay on Python (+ TypeScript
   renderer, PostGIS) until a component is explicitly **promoted**.
2. **Reject Option A for now** (do not add Rust/Go binaries to the product
   image). **Reject Option C** (do not mass-delete `native/`).
3. Every native component listed in
   `docs/engineering/NATIVE_KERNEL_DISPOSITION.md` MUST carry disposition
   `promote`, `keep-opt-in`, or `sunset`, a **review-by date**, and a
   justifying benchmark or evidence pointer.
4. **Promotion criteria** (all required before disposition may be `promote`):
   - Baseline + candidate benchmarks recorded under `benchmarks/` (or linked
     JSON already in-tree).
   - Parity fixtures green in CI (`native-geo-quality` / `native-go-quality`
     as applicable) including security-sensitive surfaces where duplicated.
   - Binary ships in the product image behind an explicit build feature flag
     (documented in `Dockerfile`), with Python fallback unless a later ADR
     makes the native path mandatory.
   - Default-path test in main product CI proves the flag-off image still
     serves without native binaries, and flag-on image exercises the native
     path.
5. **Sunset criteria**: disposition `sunset` requires a **delete-by date** and
   an owner note. After that date the code and flags are removed in a follow-up
   change; CI should not keep building sunsets past the date without an ADR
   amendment.
6. **Product image policy**: the default runtime image MUST NOT install
   `rustc`/`cargo`/`go` or `COPY` `native/` binaries. Dockerfile MUST state this
   exclusion and cite this ADR. CI asserts the exclusion while no component is
   `promote`.
7. **Security source of truth**: Python
   `meridian/acquire/urlsafety.py` (and acquisition policy modules) remain the
   SoT for SSRF, redirect, and admission policy. Go acquire may reimplement
   transport checks only as an opt-in worker and MUST stay covered by the
   cross-language conformance tests in `native-go-quality` (for example
   `tests/test_acquire_go_worker.py` loopback/`check_url` cases plus Python
   `tests/test_pipeline.py` / `tests/test_freshness_ssrf.py` policy suites).
   Do not promote Go acquire while policy drift is possible without a shared
   fixture corpus.

## Rationale

Observed CURRENT behaviour already matches Option B. Binding that behaviour
prevents documentation drift ("Rust is primary") from becoming an accidental
product claim. Promotion criteria reuse the project's existing
benchmark-and-parity discipline instead of inventing a second process.

## Consequences

- Positive: clear owner, dated reviews, image honesty, bounded dual maintenance.
- Trade-offs: self-hosted deploy does not gain Rust/Go speed until promote.
- Migration/compatibility: env flags remain valid for developers who build
  natives locally; unset flags remain the product default.
- Security/licensing/operations: SSRF SoT stays Python; embed candidates'
  licences recorded above before any future embed ADR.

## Validation plan

- `python scripts/check_native_kernels_image.py` exits 0 on the product
  `Dockerfile` and disposition table.
- `python -m unittest tests.test_check_native_kernels_image -v`
- Documentation workflow runs the check.
- No component marked `promote` until image + default-path CI exist.

## Revisit conditions

- A component meets all promotion criteria and an owner flips its disposition
  to `promote` (then extend `Dockerfile` with an explicit feature-flagged stage).
- Delaware (or successor) pilot shows Python routing/tile paths missing a
  hard latency/memory SLO that an embed (Valhalla/OSRM/Planetiler) or promoted
  Rust path fixes with licence-domain integrity preserved.
- Sunset delete-by dates arrive.