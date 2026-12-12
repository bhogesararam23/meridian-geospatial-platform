# Engineering state

**Updated:** 2026-12-13.

**Branch:** `main`.

**HEAD:** `3a22b382cecd6fdbea9b082e08e32d81d2d1e40b` on `origin/main` when this line was written. The commit that updates this line is the next one. Read `git rev-parse HEAD` if they differ.

**Working tree:** clean aside from the commit that adds this file, unless a later section says otherwise.

## Do not repeat

- Do not add a root `LICENSE`. There is no copyright-holder decision. `docs/licensing/SOFTWARE.md` records the gap.
- Do not activate `rel-m5-pilot-01-spool-webmerc`. Decoded tiles match the active archive. Protobuf bytes do not.
- Do not run tests that call `truncate_canonical` against database `meridian` on port 55432.
- Do not delete Docker volumes.
- Do not treat 114,631 entities or 13.5 million GeoNames rows as the local pilot. The pilot count last measured was 51,246.
- Do not re-implement the SQL licence gate, disk tile spool, or gateway connection release. They are on `main`.

## Active workstreams

| Id | State | Next concrete action |
| --- | --- | --- |
| OSM registry gate | implementing in this checkpoint | Commit the fail-closed `evaluation_only` check |
| Scratch-database coverage test | not run | Run `tests/test_coverage_cells.py` only against a database whose name contains `test` |
| Delaware graph artifact | not started | Export through `meridian/routing/package.py` into the object store, not into Git |
| Root software licence | blocked on owners | Do not choose one |
| Gateway rate-limit row | open | Still one Postgres increment per request. Do not cache the counter without a cross-worker design |

## Next 10 actions

1. Commit the registry OSM check and its test.
2. Push and verify `origin/main`.
3. If Docker is up, create or use `meridian_test` and run `tests/test_coverage_cells.py`.
4. If that passes, record the command in `docs/engineering/VERIFICATION_LEDGER.md`.
5. Read `meridian/routing/package.py` and design an artifact locator on `routing_graph_generations` without storing the graph as JSONB.
6. Do not point that work at a developer absolute path.
7. Leave the active tileset in place.
8. Re-read this file after any context compaction.
9. Keep dataset cards and `docs/licensing/DATASETS.md` in agreement.
10. Do not publish a release tag.
