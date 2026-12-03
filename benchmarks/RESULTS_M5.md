# GEO-0007 M5 — Search/Gazetteer Benchmarks (dev-grade)

Date: 2026-12-03. Corpus: `rel-m5-pilot-01` — 51,396 canonical entities
(48,438 GeoNames records across 19 bounded country slices + 2,957 USGS
GNIS DomesticNames Delaware records + Natural Earth demo rows), all
`licence_domains=['open']`.

Search index: generation `01a239ca-9219-77b5-b114-bb3abc50f01e`,
built via `search_index` workflow (plan → build → validate → activate),
51,397 documents / ~350k name rows / prefix index. Single-active
generation enforced; `build_complete` stats gate prevents activating
partial builds.

## Golden evaluation (`benchmarks/eval_search.py`)

17 corpus-verified queries (Latin + Devanagari + kanji + Hebrew +
exonym/romanization variants). Every target was confirmed present in
the bounded pilot slices before assertion — absent-by-design cities
(Lyon, Berlin, Moskva, Bangkok, Seoul, Athens, Zürich, Malmö) are
documented in the file header, not silently missed.

| metric | value |
|---|---|
| queries | 17 |
| hit@1 | 17/17 (100%) |
| hit@5 | 17/17 (100%) |
| MRR | 1.000 |

Per-query latency (warm, single dev Postgres): ~20–500 ms, median
~200 ms. First-query-after-idle outliers ~500 ms (buffer cache).

## Real-corpus spot checks (manual, 2026-12-03)

- forward: `paris`→Paris FR region (high); `nepal`/`नेपाल`→Nepal NP;
  `tokyo`/`東京`/`Tōkyō`/`tookyoo`→Tokyo/Tokyo Prefecture JP;
  `yerevan`/`erevan`→Yerevan AM; `jerusalem`/`ירושלים`→Jerusalem IL;
  `kathmandu`/`काठमांडू`→Kathmandu NP; `dhahran`→Dhahran SA;
  `erdenet`→Erdenet MN; `zugdidi`→Zugdidi GE; `zwickau`→Zwickau DE.
- autocomplete `yer` → Yerevan (AM locality+region), Yerusalem alt.
- reverse (48.8566, 2.3522) → Paris FR region, 442.7 m, contained=false
  (region centroid proxy — honest `admin_area` precision).
- reverse (35.6762, 139.6503) → Wada/Umegaoka/Suginami-ku localities
  2.0–2.9 km, `locality`/`admin_area` precision (nearest-doc semantics;
  no containment claim without polygon coverage).
- structured `{locality: kathmandu, country: np}` → Kathmandu NP;
  `{locality: paris, country: FR}` → Paris FR.

## Defects found by the real-data pilot (fixed)

1. `_entity_rows` geometry query flattened `chunk+[today,today]` into
   502 params vs 3 placeholders → build dead-letter at 51k scale.
2. `MAX_NEAREST=500` read as metres on geography → reverse geocode
   empty beyond 500 m. Now 100 000 m; precision tiers unchanged.
3. Structured `locality` was a parent-locality column filter →
   gazetteer place queries returned nothing. Promoted to retrieval
   text when no `q`/address context.
4. `_resolve_country` accepted only alpha-3; stored codes are alpha-2.
   Alpha-2 now accepted; alpha-3 resolves via name index or warns.

## Index build cost

51,397 docs built in ~75 min single-worker dev Postgres (~700–1200
docs/min; slower on large-WKT batches). Names+prefixes insert
batched per entity. Acceptable for dev; a production build would
parallelize `_entity_rows` chunks and batch name inserts.

## NOT RUN / limitations

- No load/concurrency benchmark (single dev DB, no concurrent query
  mix). Latency figures are single-client warm-cache.
- Golden set is small (17) and corpus-bounded; it is a regression
  harness, not a statistical quality estimate.
- Fuzzy/typo path exercised only incidentally (`tookyoo`, `parizi`);
  no dedicated misspelling golden set yet.
- Structured address queries (street+house_number) have no corpus
  coverage — GNIS Delaware slice has no street addresses at this
  granularity; path unit-tested only.
