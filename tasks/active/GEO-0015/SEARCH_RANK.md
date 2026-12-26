# GEO-0015 — Search ranking for multi-token queries

**Status:** implementation note for `task/GEO-0015-search-rank`  
**Base:** `d071594`

## Problem observed

On a PDOK BRK admin-polygon index with Dutch official names only:

- `"Den Haag"` returned unrelated municipalities whose names contain the token `den`.
- `"The Hague"` returned 0 because those English/exonym strings are not BRK names.
- `"'s-Gravenhage"` hit@1.

This change does **not** invent aliases on PDOK entities.

## Evidence in code

- `retrieve.retrieve` prefix path keys on the first 3 characters of the normalized query. For `"den haag"` that key is `den`, and `token_prefixes` stores every name token’s first 3 characters. Names such as `alphen aan den rijn` therefore enter the candidate set.
- Autocomplete already requires the **full** query as a name or later-token prefix. Search retrieval did not.
- `rank.rank_candidates` awards `token_coverage = 30 * |Q ∩ N| / |Q|`. Matching only `den` yields 15 points. `rank_candidates` returns every retrieved candidate, so those rows occupy the result list when no exact name exists.
- Token/`tsvector` retrieval already ANDs all query terms, so it is not the source of the `den`-only hits.

Reproduction without a database (`rank_candidates` on constructed candidates): `"Den Haag"` scored `Alphen aan den Rijn` / `Capelle aan den IJssel` / `Den Helder` at 20.685 with `token_coverage: 15.0`. `"'s-Gravenhage"` scored 175.685 on the official-name query.

## Alternatives considered

1. **Invent `Den Haag` / `The Hague` aliases on PDOK rows.** Rejected: names must come from a real source.
2. **Dutch stopword list (`den`, `aan`, …).** Rejected: language-specific, and `"Den Helder"` is a real official name that must still match as a phrase.
3. **Ranking-only score tweak, still returning weak rows.** Rejected: with no exact `"Den Haag"` document, low-scoring `den` overlaps would still fill `limit`.
4. **Chosen:** keep exact / phrase / full-query prefix matches; drop multi-token candidates that cover no distinctive query token; tighten multi-token prefix retrieval to the same full-query prefix rule as autocomplete.

## Distinctive-token rule

- Query tokens of length ≥ 4 are distinctive.
- If any distinctive token exists, a non-exact candidate must share at least one of them (`"New York City"` can still match `"New York"` via `york`).
- If **every** query token is distinctive, a non-exact candidate must cover **all** of them. Live NL eval after GeoNames ingest returned a POI named `Atlantis` for the negative query `Atlantis Prime`; that partial overlap is now dropped.
- If every query token is shorter than 4, the candidate must cover **all** query tokens, unless the name is an exact, phrase, or full-query prefix match (`"Den Haa"` can still prefix-match `"Den Haag"`).
- Single-token queries are unchanged.

## Ranking version

`RANKING_VERSION` is `1.4`. Ranking is applied at query time. After the 2026-12-27 admin-name rebuild, the live NL generation `01a2b4ab-63a0-7855-96b4-9a05a67b9e30` still records ranking_version `1.3` because that generation was not rebuilt. Query-time ranking 1.4 is what the live search process runs. Weights are otherwise unchanged.

## Ranking 1.4 — comma context

Live independent NL eval returned no hits for `Bergen, Noord-Holland` and other comma-qualified homonyms. Retrieval required the full string as a name, and ranking 1.3 required every distinctive token to appear in the name.

Chosen behaviour:

- Split on the first comma. Retrieve and score the left-hand place text.
- Keep a candidate only when the qualifier matches stored admin fields, a resolved admin/locality name in the same generation, or a shared municipality `admin2_code`.
- Do not invent `Friesland` as an alias of PDOK `Fryslân`.
- Drop prefix-neighbour names that have no name evidence for the place text.

## Verification

Unit tests over `rank` / retrieve prefix helpers. Live NL e2e after GeoNames ingest: `"The Hague"` hit@1 via GeoNames alternate names; `"Den Haag"` hit@1 `The Hague`. `"Atlantis Prime"` returns no hits under ranking 1.3.
