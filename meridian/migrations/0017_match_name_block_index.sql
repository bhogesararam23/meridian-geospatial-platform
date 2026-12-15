-- GEO-0011 / M9 — scale fix for entity-resolution name blocking.
--
-- MatchEngine._name_candidates selects entities whose current name
-- assertion, under the SAME normalisation used for scoring, starts with
-- the source record's block prefix. That predicate had no supporting
-- index, so every source record triggered a regexp evaluation over every
-- current assertion (O(records x assertions)). Measured on the regional
-- pilot DB: 20 ms per lookup at 35k assertions (seq scan), and during the
-- first regional pilot attempt three workers sat in this query for
-- minutes while the rest waited on their locks.
--
-- The index covers only a bounded 32-char prefix of the normalised name
-- (some names normalise past the btree row limit — an unbounded
-- expression index failed to build with "index row size 2920 exceeds
-- btree version 4 maximum 2704"). Block prefixes are <= 32 chars
-- (default 4), so left(norm, 32) LIKE 'prefix%' is equivalent to
-- norm LIKE 'prefix%'. Only predicate='name' (the default
-- name_predicate) is indexed; other predicates fall back to a scan.
CREATE INDEX assertions_entity_name_block_idx
    ON assertions ((left(btrim(regexp_replace(regexp_replace(
            lower(btrim(value #>> '{}')), '[^\w\s]', ' ', 'g'),
            '\s+', ' ', 'g')), 32)) text_pattern_ops)
    WHERE subject_type = 'entity' AND status = 'current'
      AND predicate = 'name';
