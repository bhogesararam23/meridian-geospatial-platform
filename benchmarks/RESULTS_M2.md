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
    "extraction_2000_records_s": 489.4,
    "extraction_2000_records_total_s": 4.087,
    "assertion_insert_per_s": 869.7,
    "proposal_submit_verdict_decide_per_s": 20.45,
    "bitemporal_query_ms_p50": 18.13,
    "bitemporal_query_ms_p95": 116.32,
    "spatial_bbox_query_ms_p50": 0.63,
    "spatial_bbox_query_ms_p95": 1.96,
    "geometry_versions_count": 500,
    "external_id_lookup_ms_p50": 1.33,
    "external_id_lookup_ms_p95": 16.38,
    "provenance_traversal_200_links_s": 413.4,
    "provenance_links_returned": 201,
    "rows_entities": 1,
    "rows_assertions": 2901,
    "rows_source_records": 2000,
    "rows_geometry_versions": 500,
    "rows_proposals": 201,
    "rows_change_events": 402,
    "db_size_mb": 24.990179
  }
}
```
