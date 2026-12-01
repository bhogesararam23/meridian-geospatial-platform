# GEO-0003 benchmark results

Run: `python benchmarks/bench_pipeline.py --mb 64 --prof-kib 256`

```json
{
  "benchmark": "GEO-0003 pipeline",
  "python": "3.13.5",
  "platform": "nt",
  "archive": {
    "payload_mb": 64,
    "ingest_s": 0.239,
    "ingest_mib_s": 268.3,
    "dedup_s": 0.243,
    "dedup_hit": true,
    "get_verify_s": 0.1384,
    "store_verify_s": 0.138,
    "store_verify_ok": true,
    "entries": 2,
    "blobs_checked": 1
  },
  "profiler": {
    "geotiff": {
      "format": "tiff",
      "confidence": "high",
      "ms_per_file": 1.52,
      "file_kib": 256
    },
    "geojson": {
      "format": "geojson",
      "confidence": "medium",
      "ms_per_file": 2.398,
      "file_kib": 256
    },
    "csv": {
      "format": "csv",
      "confidence": "medium",
      "ms_per_file": 2.385,
      "file_kib": 256
    },
    "unknown": {
      "format": "unknown",
      "confidence": "none",
      "ms_per_file": 1.349,
      "file_kib": 256
    }
  }
}
```
