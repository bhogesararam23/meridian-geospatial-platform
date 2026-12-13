# Multi-source attribute conflicts — research note

**Status:** research helpers (`meridian.match.conflicts`).  
Does **not** merge entities (MatchEngine already refuses merges).

## Intent

When multiple admitted sources assert values for the same entity key,
report field-level disagreements and licence domains. Missing values
are not treated as conflicts.

## Non-goals

- Auto-choosing a winner.
- Overwriting historical assertions.
- Cross-domain attribute copy from OSM evaluation_only into open product.

## Next

1. Feed candidate_matches bundles into conflict summaries in ops tooling.
2. Surface conflict counts in coverage intelligence Q&A.
