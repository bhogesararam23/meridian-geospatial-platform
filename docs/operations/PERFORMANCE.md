# M2 Performance Report (GEO-0004)

Environment: Python 3.13.5, PostgreSQL 16.4, PostGIS 3.4,
`postgis/postgis:16-3.4` Docker on local Windows host. Synthetic data.
Full raw output: `benchmarks/RESULTS_M2.md`.

| Metric | Result |
|---|---|
| Extraction (GeoJSON → source_records) | ~427 records/s (2000 rec, 4.7s total incl. run overhead) |
| Assertion insert | ~416/s |
| Proposal submit+verdict+decide | ~41/s (200 proposals, full policy path) |
| Bitemporal query (500 assertions, as-of world) | p50 5.27ms, p95 8.55ms |
| Spatial bbox query (500 geometries, GiST `&&`) | p50 0.70ms, p95 18.92ms |
| External-ID lookup (500 mappings) | p50 0.66ms, p95 1.86ms |
| Provenance traversal (200 links, depth 3) | ~1436 links/s |
| DB size after bench | ~24 MB |

## Methodology & honest limits

- Single-node dev container, default Postgres config, no tuning.
- Volumes are hundreds-to-thousands of rows — **demonstrated capacity,
  not production capacity**. Global scale (billions of assertions) will
  need: partitioning strategy (ADR-0005 H3/S2 still deferred —
  partitioning prototype evidence is a next-milestone task), read
  replicas, connection pooling, and possibly columnar analytics tier
  (ADR-0006 Option B components).
- Proposal path is intentionally heavyweight (verdict + full policy) —
  41/s is the *governed write* rate; bulk assertion staging runs faster.
- Hot spots to watch at scale: `assertions` subject+predicate index,
  `provenance_links` BFS (currently per-node queries), GIN index on
  `change_events.affected_ids`.
