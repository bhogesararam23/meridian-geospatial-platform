# GEO-0013 blockers

- HTTP forward-geocode sample was run (see `benchmarks/results/http_search_geo0013.json`). `load_m9.py` itself was still not executed.
- Coarse tile features are spooled to disk per tile. Encoding still loads one tile's features. The licence gate still holds entity state. Parquet and GeoPackage still build an in-memory table.
- Delaware routing is still the existing graph, not a new generation workflow.
- No second road source admitted. S3 multipart was not integration-tested. No independent review.
