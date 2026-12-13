# Decision log

## 2026-12-13 — Do not add a software licence

No root `LICENSE` exists. Choosing MIT, Apache-2.0, or another SPDX id would be a copyright grant. That was not done.

## 2026-12-13 — OSM cards must be evaluation-only

`acquire/policy.py` already refuses `licence_domain=osm`. The registry previously only warned if `evaluation_only` was missing, so CI could stay green while a card looked publishable. The registry now returns an error. Existing quarantined OSM cards already had the flag. Admission status was not changed.

## 2026-12-13 — Spool tileset stays built

Decoded MVT matches the active archive on 459 tiles. Compressed protobuf bytes do not. Activation would retire `rel-m5-pilot-01-adr0016-webmerc`. That was not done.

## 2026-12-13 — Routing package locator is a store key

`routing_graph_generations.stats.package` records content-addressed `key` + digests + counts. It must not embed the graph payload or treat a developer absolute path as the contract. Resolution uses `ObjectStore.get_key`.

## 2026-12-13 — Language strategy is PROPOSED

`docs/architecture/LANGUAGE_STRATEGY.md` and `TARGET_ARCHITECTURE.md` are evidence-oriented proposals. They are not ADRs. No Rust/Go code lands until toolchains exist and parity baselines are recorded.

## 2026-12-13 — MRGBIN01 for Rust offline graphs

Dense remapped edge tables (``MRGBIN01``) are the contract for
``meridian-geo edge-route-bin``. Package JSON remains the archival export;
``.mrgbin`` is a derived compute artifact under ``data/artifacts/`` (gitignored).

## 2026-12-13 — Shortest + turn_penalty unit mix

Python ``RoutingGraph.route`` with ``objective=shortest`` still adds
``turn_penalty_s`` (seconds) into a metre cost. That biases path choice versus
true shortest distance. Rust shortest does not. Corridor parity patches
``turn_penalty_s`` to 0; a later ADR should either apply turn costs only for
``fastest`` or document the mix as intentional.

## Rejected

- Caching the Postgres rate-limit counter in process. ADR-0015 keeps the counter in Postgres so workers share one count. A local cache would under-count across processes. Not implemented.
- Running the coverage database test against the pilot. `truncate_canonical` would erase it.
