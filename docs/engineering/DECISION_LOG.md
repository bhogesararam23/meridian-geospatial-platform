# Decision log

## 2026-12-13 — Do not add a software licence

No root `LICENSE` exists. Choosing MIT, Apache-2.0, or another SPDX id would be a copyright grant. That was not done.

## 2026-12-13 — OSM cards must be evaluation-only

`acquire/policy.py` already refuses `licence_domain=osm`. The registry previously only warned if `evaluation_only` was missing, so CI could stay green while a card looked publishable. The registry now returns an error. Existing quarantined OSM cards already had the flag. Admission status was not changed.

## 2026-12-13 — Spool tileset stays built

Decoded MVT matches the active archive on 459 tiles. Compressed protobuf bytes do not. Activation would retire `rel-m5-pilot-01-adr0016-webmerc`. That was not done.

## Rejected

- Caching the Postgres rate-limit counter in process. ADR-0015 keeps the counter in Postgres so workers share one count. A local cache would under-count across processes. Not implemented.
- Running the coverage database test against the pilot. `truncate_canonical` would erase it.
