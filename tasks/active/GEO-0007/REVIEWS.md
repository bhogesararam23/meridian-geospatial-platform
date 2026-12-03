# GEO-0007 — Adversarial Reviews (Workstream Q)

Three independent review passes over the M5 implementation. Each lists
findings with disposition. Reviews are self-conducted but adversarial:
every claim was verified against code or a live reproduction.

## Review 1 — Correctness & data integrity

Scope: `meridian/search/*`, `meridian/extract/geonames.py`,
`meridian/extract/adapters.py`, `meridian/pipeline/stages.py`,
migration 0009.

| # | Finding | Severity | Disposition |
|---|---------|----------|-------------|
| 1.1 | `_insert_doc` VALUES clause had 30 placeholders for 32 params → every doc insert failed on first real build | blocker | FIXED (rewrote VALUES; verified live: 258 docs built) |
| 1.2 | Fuzzy retrieval `ORDER BY greatest(s1,s2)` referenced SELECT aliases inside a function — Postgres rejects alias refs in expressions | blocker | FIXED (subquery with `sim` column) |
| 1.3 | `norm %% %s` trigram operator: psycopg3 requires `%%` escaping — initially "fixed" to single `%` which psycopg rejected | blocker | FIXED (restored `%%`, verified) |
| 1.4 | `subject_id = ANY(%s::uuid[])` — assertions.subject_id is `text`, entity ids are uuid → `text = uuid` operator error | blocker | FIXED (dropped cast; text[] comparison) |
| 1.5 | CASE WHEN %s IS NULL → `IndeterminateDatatype` for NULL geometry | blocker | FIXED (`%s::text` casts) |
| 1.6 | rank.py lang/script signals only inspected `names[0]` — a doc whose primary name is `und` but carries a `fr` alt never scored lang_match | medium | FIXED (iterate all names, early-exit when both hit) |
| 1.7 | A crashed `build_generation` left status='building' with partial rows; `activate_generation` re-validates and could activate a partial index | high | FIXED (`stats.build_complete` flag set only at end of build; `validate_generation` requires it) |
| 1.8 | Geometry pick ordered by `valid_from DESC` only — a future-dated version could beat the currently-covering one | medium | FIXED (ORDER BY prefers window covering today, then newest) |
| 1.9 | `structured_geocode` country field did `upper()[:3]` — "Germany"→"GER"≠"DEU", silently wrong filter | medium | FIXED (`_resolve_country`: 3-letter passthrough else exact-name lookup against country docs; unresolved → warning + unconstrained) |
| 1.10 | `admin1_match`/`admin2_match` weights declared but never scored | low | ACCEPTED — context weights reserved; documented in rank.py |
| 1.11 | `phrase_match` uses substring `q in norm` — "york" earns phrase bonus on "new york" | low | ACCEPTED — substring bonus is bounded (+15) and directionally correct for toponyms |
| 1.12 | `/v1/search` passed `bbox=` kwarg that `forward_geocode` doesn't accept → 500 on any bbox query | medium | FIXED (pass `viewbox=`) |

## Review 2 — Licensing, provenance, rights

Scope: document builder provenance, licence propagation, adapter
licence handling, card changes.

| # | Finding | Severity | Disposition |
|---|---------|----------|-------------|
| 2.1 | `search_documents.licence_domains` comes from `entities.licence_domains` — entity-level union, not per-attribute. An entity mixing `open`+`restricted` attrs would expose restricted names under `open` search docs | medium | ACCEPTED-LIMITED — canonical model asserts licence at entity level today; per-assertion licence_domains exist in `assertions` and are carried in `_entity_rows` but not yet projected into name rows. Follow-up: project assertion-level domains into search_names. Recorded as known limitation. |
| 2.2 | `search_document_sources` links docs→source_records→datasets for licence audit; ON CONFLICT DO NOTHING makes rebuild idempotent | — | verified by test (`test_licence_domains_propagate`) |
| 2.3 | GeoNames card: added 19 per-country zip URLs + alternateNamesV2.zip — all `https://download.geonames.org/export/dump/` official dump host, same licence (CC-BY-4.0) as card | — | verified live (HEAD 200, sizes sane) |
| 2.4 | usgs-gnis card: declared shapefile URL was 404 (stale); replaced with live DomesticNames_*_Text.zip URLs on the same USGS TNM host, CC0 unchanged | — | verified live |
| 2.5 | geonames `alternatenames` column → `alt_names` attribute preserves source variants verbatim; `alternateNamesV2` lang tags → `alt_names_v2` with preferred/short/colloquial/historic flags — no invented languages (`post`/`iata` codes stripped of lang) | — | verified in adapter tests |
| 2.6 | `romanize` returns None for unsupported scripts — never fabricates Latin; `lang` falls back to `und` or unambiguous script-derived tag only | — | verified in normalize tests |
| 2.7 | G-NaF deferred: mail-generation carve-out irrelevant to gazetteer but "conditional commercial use" needs rights review before redistribution | — | documented disposition in WORKLOG |

## Review 3 — API surface, security, operations

Scope: `meridian/search/server.py`, `jobs.py`, workflow integration,
ops runbook.

| # | Finding | Severity | Disposition |
|---|---------|----------|-------------|
| 3.1 | No auth on search API — same posture as tile server (local/dev service); CORS default `*` only when `MERIDIAN_SEARCH_CORS_ORIGINS` unset | medium | ACCEPTED for dev; deployment must set explicit origins. Documented in server docstring. |
| 3.2 | Query length capped (300 chars), limit capped (50), bbox/proximity validated, lat/lon range enforced by FastAPI + service | — | verified in server tests (14 cases) |
| 3.3 | `_run` opens a fresh connection per request — no pooling; fine at pilot scale, note for production | low | ACCEPTED |
| 3.4 | `search_validate` stage raises PermanentError on failed validation → generation marked 'failed', workflow fails loudly rather than activating a bad index | — | verified by design + test |
| 3.5 | `search_plan` reuses an existing 'building' generation for idempotent retry — a crashed build resumes rather than duplicating | — | verified |
| 3.6 | Rollback = activate a retired generation; `activate_generation` allows status in (validating, building, retired) and re-validates — building gens now additionally require `build_complete` (finding 1.7) | — | verified in `test_single_active_generation` (activate→retire→rollback cycle) |
| 3.7 | Single-active-generation enforced by partial unique index `search_gen_one_active` — DB-level, not app-level | — | verified |
| 3.8 | Latent: `search_documents.entity_id` FK means generations pin to entities; entity deletion would cascade — canonical entities are never hard-deleted (lifecycle_status), so safe | — | reviewed, no action |

## Summary

- 12 correctness findings: 9 fixed, 3 accepted-with-rationale.
- 7 rights findings: all verified or dispositioned; 1 known
  limitation recorded (assertion-level licence projection).
- 8 ops/API findings: all verified; auth posture documented.

Tests re-run after fixes: see WORKLOG for exact commands/results.

## Round 4 — real-corpus adversarial pass (post-pilot)

The 51k-doc pilot index surfaced defects invisible at demo scale;
all dispositioned FIXED in commit 6d45ce9:

1. search_build dead-letter: `_entity_rows` passed
   `chunk+[today,today]` as a single param element → psycopg expanded
   to 502 params vs 3 placeholders. Fixed to `(chunk, today, today)`.
2. reverse_geocode returned empty beyond 500 m: `MAX_NEAREST=500`
   was metres on geography, not km. Fixed to 100 000 m.
3. structured_geocode `{locality: X}` filtered on parent
   `locality_name` column → gazetteer place queries always empty.
   `locality` now promotes to retrieval text absent address context.
4. `_resolve_country` accepted only alpha-3 while stored codes are
   alpha-2 → 'np'/'NP'/'FRA' unresolved or wrongly passed through.
   Alpha-2 accepted; alpha-3 resolves via name index or warns.

Residual risks (accepted, dev-grade): assertion-level licence
projection into name rows; no street-address corpus coverage;
single-node build throughput (~75 min / 51k docs).
