# GEO-0013 blockers

- HTTP forward-geocode sample was run (see `benchmarks/results/http_search_geo0013.json`). `load_m9.py` itself was still not executed.
- Coarse tile features are spooled to disk per tile. Encoding still loads one tile's features. The licence gate no longer loads entity payloads before it rejects a release. Parquet and GeoPackage still build an in-memory table and are refused when the scope exceeds 2000 entities.
- Delaware routing is still the existing graph, not a new generation workflow.
- No second road source admitted. S3 checksum reuse is unit-tested with a fake client. Live s3mock/MinIO was not running for this change. No independent review.
