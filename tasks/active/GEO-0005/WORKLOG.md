# Work log — GEO-0005

## 2026-12-02 — Baseline verified, task started

- `main` = `origin/main` = `49e90bc`, clean tree. GEO-0004 complete
  (206 tests, migrations 0001–0004, policy/1.1).
- Deps added for M3: pyshp==2.3.1 (shapefile), h3==4.2.1,
  s2sphere==0.2.5 (blocking benchmark); pyarrow 24.0.0 already present
  (GeoParquet). GeoPackage read via stdlib sqlite3 + GeoPackageBinary
  parsing — no geopandas/fiona dependency.
- ADR-0007 decision pending prototype evidence; Postgres-backed queue is
  the leading candidate (SKIP LOCKED, same durability domain as canonical
  store, zero new infrastructure).
