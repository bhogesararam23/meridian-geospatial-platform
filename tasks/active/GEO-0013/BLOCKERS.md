# GEO-0013 blockers

- HTTP forward-geocode sample was run (see `benchmarks/results/http_search_geo0013.json`). `load_m9.py` itself was still not executed.
- Coarse tile features are spooled to disk per tile. Encoding still loads one tile's features. The licence gate no longer loads entity payloads before it rejects a release. Parquet and GeoPackage still build an in-memory table and are refused when the scope exceeds 2000 entities.
- Delaware routing is still the existing graph, not a new generation workflow.
- No second road source admitted. Live checks used adobe/s3mock, not AWS S3. The spool candidate is built and was not activated because its protobuf bytes differ from the active archive even though decoded tiles match. `load_m9.py` has been executed; the Windows sampler crashed on `/proc` and is now guarded. No independent review. No search SQL change yet.
