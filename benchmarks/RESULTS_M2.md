# M2 Canonical Benchmarks

```json
{
  "environment": {
    "python": "3.13.5",
    "postgres": "16.4 (Debian 16.4-1.pgdg110+2)",
    "postgis": "3.4",
    "host": "local docker postgis/postgis:16-3.4"
  },
  "measurements": {
    "extraction_2000_records_s": 427.3,
    "extraction_2000_records_total_s": 4.681,
    "assertion_insert_per_s": 416.3,
    "proposal_submit_verdict_decide_per_s": 40.78,
    "bitemporal_query_ms_p50": 5.27,
    "bitemporal_query_ms_p95": 8.55,
    "spatial_bbox_query_ms_p50": 0.7,
    "spatial_bbox_query_ms_p95": 18.92,
    "geometry_versions_count": 500,
    "external_id_lookup_ms_p50": 0.66,
    "external_id_lookup_ms_p95": 1.86,
    "provenance_traversal_200_links_s": 1435.6,
    "provenance_links_returned": 200,
    "rows_entities": 1,
    "rows_assertions": 2900,
    "rows_source_records": 2000,
    "rows_geometry_versions": 500,
    "rows_proposals": 201,
    "rows_change_events": 402,
    "db_size_mb": 24.392163
  }
}
```
