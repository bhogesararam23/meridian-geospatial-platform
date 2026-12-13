# Decision log

## 2026-12-13 — Go acquire rate_limited metric (0.1.21)

Token-bucket denials increment both `completed_err` and dedicated
`rate_limited`. Co-located quota pressure is observable without Redis/
distributed counters. Policy authorization remains Python-only.

## 2026-12-13 — CAS incoming staleness is report-only

`incoming_staleness_report` ages `.incoming-` / `.tmp-` leftovers with a
grace window. Integrity audit folds stale counts but never deletes —
ops call `purge_tmp` after review so in-progress puts stay protected.

## 2026-12-13 — Go acquire drain rejects until quit (0.1.20)

After `drain`, the worker stays alive, rejects new tickets with
`error=cancelled`, increments `rejected_while_draining`, and finishes
in-flight work. `quit`/`exit` still terminate. No dataset authorization
in Go; Python policy remains authoritative.

## 2026-12-13 — Package structure QC is integrity + graph QC fold

`package.verify_structure` re-hashes payload digests then runs edge
coordinate, dangling, turn-ref, and directionality completeness QC.
Unknown oneway stays exploratory — never mapped to asserted `no`.

## 2026-12-13 — Rate-limit reserve production default remains 1

`summarize_trial` / `fairness_score` / `abuse_burst_model` compare
scratch trials to analytical models. Multi-worker imbalance and
attacker burst amplification are expected under reserve>1. Do not
change `MERIDIAN_RATELIMIT_RESERVE` without scratch-DB evidence and
owner approval.

## 2026-12-13 — CAS integrity evidence requires executed digest sample

`evaluate_artifact_integrity_evidence` refuses inventory/config-only
completeness. `sample_ok=true` and `outcome=passed` from
integrity-audit / catalogue rehash are required.

## 2026-12-13 — USGS NTD quarantined (HERE lineage); NTAD not admitted

USGS NTD catalog text states TIGER/Line base supplemented with HERE for
tile-cache base maps. Free download ≠ redistribution clearance. BTS NTAD
layers remain `not_admitted` pending per-layer rights + directionality
schema audit. OSM stays evaluation_only. Only TIGER is `admitted_pilot`.

## 2026-12-13 — Acquire scheduler is file-lease bounded, not a bus

`AcquireScheduler` / `worker_loop` coordinate co-located workers with
leases, idempo, rate spacing, and drain. They never authorize datasets.
No Kafka/NATS/gRPC until measured need.

## 2026-12-13 — Toy CH has Rust↔Python parity; still not router-wired

Witness CH lives in `meridian.routing.ch_research` and Rust `ch` /
`ch-parity` / engine-batch `ch_research`. Path/triangle parity holds.
Not production CH/CRP; do not wire into OfflineRoutingService without
DE-scale evidence and an ADR.

## 2026-12-13 — Second road source remains evaluation/not_admitted

HPMS/ARNOLD and OSM are inventoried via `second_source_eval`. Facility
Type does not yield safe yes/reverse. OSM stays evaluation_only. No
admission without rights review + orientation semantics.

## 2026-12-13 — Soft-mode fillers stay research; OSM blocked

Soft-mode sidewalk/bike attributes are inventoried against candidate
sources. Municipal ADA GIS may fill gaps after per-jurisdiction rights
review. OSM soft-mode tags remain evaluation_only and must not appear as
product fillers in coverage gap analysis.

## 2026-12-13 — MRALT01 sidecar auto-discover next to mrgbin

`MrgbinRouter` loads `graph.mralt` when present (or env override). Does
not change MRGBIN01 or invent MRGBIN02. Catalogue `generation_id` must
propagate for pin/lookup.

## 2026-12-13 — Partitioned road-graph artefacts (proposed)

ADR-0018 proposes geographic/admin MRGBIN01 partitions plus a
content-addressed border-overlay stitch. DE evidence: border 0.078%;
stitch matched full Dijkstra on reachable sample ODs. Not accepted until
owner review. MRGBIN02 not introduced for partitioning alone.

## 2026-12-13 — DE ALT preferred over bi for expansion (research)

On DE mrgbin OD sample, ALT settled ≈0.16× unidirectional Dijkstra;
bidirectional ≈0.95×. Synthetic undirected grid previously favoured uni.
Do not generalise grid results to road topology.

## 2026-12-13 — Do not add a software licence

No root `LICENSE` exists. Choosing MIT, Apache-2.0, or another SPDX id would be a copyright grant. That was not done.

## 2026-12-13 — OSM cards must be evaluation-only

`acquire/policy.py` already refuses `licence_domain=osm`. The registry previously only warned if `evaluation_only` was missing, so CI could stay green while a card looked publishable. The registry now returns an error. Existing quarantined OSM cards already had the flag. Admission status was not changed.

## 2026-12-13 — Spool tileset stays built

Decoded MVT matches the active archive on 459 tiles. Compressed protobuf bytes do not. Activation would retire `rel-m5-pilot-01-adr0016-webmerc`. That was not done.

## 2026-12-13 — CI env isolation (port + password)

`test_build_spool_pilot_db` pinned `MERIDIAN_PG_PORT=55432` without
restore → Canonical CI Connection refused. Fixed with
`_restore_pg_env` + tearDown. Follow-on: `test_pg_env_isolation`
dsn helper set `MERIDIAN_PG_PASSWORD=x` without restore → mid-suite
password auth failures. Fixed with setUp/tearDown snapshot. Canonical
green on `a5731a0`. Native Geo installs full `requirements.txt`;
Registry scoped away from full discover.

## 2026-12-13 — Directionality completeness model

`meridian.routing.directionality` distinguishes asserted
yes/reverse/no from unknown. Package export records completeness.
`unknown` remains exploratory both-ways — not equivalent to `no`.
Second source not admitted (see ROAD_SOURCE_DIRECTIONALITY.md).

## 2026-12-13 — HPMS Facility Type is incomplete for admission

FHWA Facility Type codes 1/2/3 assert one-way vs two-way but do **not**
encode travel direction relative to digitization. Schema audit maps
code 2 → asserted `no`; codes 1/3 → `unknown` with
`geometry_direction=unknown`. HPMS/ARNOLD remains **not admitted** until
an orientation/LRS direction field is inventoried on a real extract and
licence carded (`meridian.routing.sources.hpms_schema`).

## 2026-12-13 — TLS / PITR probes refuse file-only completeness

`scripts/tls_deploy_probe.py` and `scripts/pitr_probe.py` report
configuration presence but set `complete=false` unless a live TLS
handshake (`--url`) or a recorded PITR drill log (`--drill-evidence`)
exists. Config files alone are not deployment evidence.

## 2026-12-13 — DE mrgbin oneway bytes are all bidirectional (expected)

`graph-degrees` on `de_active.mrgbin` reports `directed_arcs == 2 × edges`
and sinks=sources=0. Root cause: TIGER admission always sets
`oneway='unknown'` (`meridian/routing/tiger.py`); `_oneway_u8` maps
unknown/no → 0 (both ways) per `MRGBIN_FORMAT.md`. Not an encoder bug —
SCC≡undirected on DE is therefore expected until a second road source
with real direction fields is admitted. Contract covered by
`tests/test_mrgbin_oneway_encode.py`.

## 2026-12-13 — Spool MVT byte gap root cause + fix (still not activated)

Probe showed identical JSON/decoded tiles with divergent protobuf because
`TileSpool` writes `sort_keys=True` NDJSON while direct encode iterated
unsorted property dicts; `mapbox_vector_tile` packs tags in iteration
order. `_canonical_mvt_feature` + `BUILD_VERSION=1.3` make direct and
spool encodes byte-identical on fixtures. **Do not activate** the old
`rel-m5-pilot-01-spool-webmerc` candidate — rebuild under 1.3 and
compare archives before any activation decision.

## 2026-12-13 — spool13 built; twin confirms content stability; still not activated

`rel-m5-pilot-01-spool13-webmerc` (BUILD 1.3) and twin `spool13r` share
sha `b33c8ed0…`. Tile payloads match the 1.2 spool candidate; archive
container hashes differ. Vs active ADR-0016: 459 compressed mismatches,
0 decode mismatches. Activation still requires owner approval (decoded
swap) or a fresh 1.3 rebuild of the serving archive for byte identity.

## 2026-12-13 — Routing package locator is a store key

`routing_graph_generations.stats.package` records content-addressed `key` + digests + counts. It must not embed the graph payload or treat a developer absolute path as the contract. Resolution uses `ObjectStore.get_key`.

## 2026-12-13 — Language strategy is PROPOSED

`docs/architecture/LANGUAGE_STRATEGY.md` and `TARGET_ARCHITECTURE.md` are evidence-oriented proposals. They are not ADRs. No Rust/Go code lands until toolchains exist and parity baselines are recorded.

## 2026-12-13 — MRGBIN01 for Rust offline graphs

Dense remapped edge tables (``MRGBIN01``) are the contract for
``meridian-geo edge-route-bin``. Package JSON remains the archival export;
``.mrgbin`` is a derived compute artifact under ``data/artifacts/`` (gitignored).

## 2026-12-13 — Rust MVT uses y-down (spec native)

`mapbox_vector_tile` (Python) defaults to y-up on decode; Rust `mvt` 0.10
encodes y-down. Rings match after `y'=extent-y`. Future Rust tile workers
should keep **y-down** (MVT native). Do not force byte identity with Python
encoders unless a renderer requires it. Structural parity + documented
convention is the activation gate, not protobuf bit-identity.

## 2026-12-13 — Defer Rust haversine FFI for search ranking

Synthetic 5000-candidate probe (`benchmarks/rank_haversine_share.py`):
haversine loop ~2.9 ms (high share vs text sort, low absolute). Retain
Python `_haversine_m` until real ranking p99 or larger N justifies FFI.

## 2026-12-13 — MVT dual-run activation criterion

Multi-layer partition dual-run (`encode-mvt-layers` + harness) confirms
structural parity. Production tile encode stays Python until a worker
migration ADR; dual-run is the regression gate, not byte identity.

## 2026-12-13 — Defer memmap for MRGBIN01 load

DE graph load is ~50–70 ms; undirected connectivity analyze is ~5 ms.
`memmap2` would add a dependency primarily for the read phase; parse still
builds owned `Edge` vectors. Deferred until a profile shows page-cache /
peak-RSS pressure on larger-than-DE graphs. Road_class string interning
landed instead as a smaller win.

## 2026-12-13 — Defer PyO3 for NDVI / ranking FFI

Synthetic NDVI ~6× and haversine absolute costs do not yet justify a
PyO3/cdylib dependency in the Python package. Prefer CLI/gRPC dual-run
and opt-in env flags until COG block profiles show GIL-bound hot paths.
Community reports emphasize GIL release + buffer views when FFI does land.

## 2026-12-13 — Shortest excludes turn_penalty seconds

Python ``RoutingGraph`` mixed ``turn_penalty_s`` into ``objective=shortest``
(metres + seconds), biasing paths versus Rust. Fixed: ``_turn_penalty()``
returns 0 for shortest and the profile table for fastest. Covered by
``test_shortest_excludes_turn_penalty_seconds``.

## 2026-12-13 — Retain XYZ coverage cells; geohash research-only

DE bbox sampling (`geohash_vs_xyz_de_2026-12-13.json`): Web Mercator XYZ
z11 ≈ 72 cells vs geohash precision-6 ≈ 14k cells for the same sample grid.
Geohash remains a hierarchical-ID experiment (`meridian-geo` CLI); coverage
indexing stays XYZ. No hybrid-ID migration without a dedicated ADR.

## 2026-12-13 — Retain Shapely/GEOS for tile simplify

Rust Douglas–Peucker (`simplify_rdp`) matched Shapely `out_len` but ran
~0.74× at 50k×20 (tol=0.5). Tile `simplify_for_zoom` stays Shapely
`preserve_topology=True` for polygons; Rust RDP is for GEOS-free/WASM paths.

## 2026-12-13 — Retain planar offline snap; sphere XT research-only

`benchmarks/snap_planar_vs_sphere.py`: DE mid-lat Δ≈6 m; equator Δ≈1.3 m;
high-lat (65°) Δ≈99 m; polar_75 Δ≈253 m; polar diagonal Δ≈916 m.
Offline package snap stays planar equirectangular (documented warning).
Sphere `cross-track` / `closest_on_segment` remain research until a
high-latitude product path needs them — mid-lat Δ alone is not enough
to justify a default switch.

## 2026-12-13 — Rate-limit reservation visibility for ops trials

`reservation_snapshot()` + Prometheus gauges on gateway `/metrics`
(`meridian_ratelimit_{reserve_size,units_held,bucket_count}`) support
`MERIDIAN_RATELIMIT_RESERVE=8` trials without Redis. Default remains 1.

## 2026-12-13 — Dual Earth radii (search vs routing) documented

`meridian.search.rank` uses R=6_371_000 m; `meridian.routing.network`
uses R=6_371_008.8 m. Difference ≈0.15 m on a 1° equator arc. Rust
`polyline-length` defaults to search R; `--routing` selects network R.
Unifying radii requires an ADR — do not silently change either constant.
Draft: `decisions/adr/ADR-0017-earth-radius-constants.md` (**proposed**).

## 2026-12-13 — Thin sphere kernels over geographiclib for buffers

Destination/midpoint/haversine remain mean-sphere (R=6_371_000) matching
existing search ranking. Community from-scratch timings (~0.23 µs
haversine) support avoiding Vincenty/geographiclib until ellipsoid
error is profiled as material. Search `radius_bbox` uses analytic
δ-lat / ``asin(sin δ / cos φ)`` lon half-width (not cardinal destinations
alone — those under-cover near poles). Reverse-geocode `_nearby_boxes`
now calls `radius_bbox` + `split_lonlat_bbox`.

## 2026-12-13 — Signed along-track (atan2), not acos-only

Research `along_track_m` used an acos formula that is always non-negative,
so `closest_on_segment` clamped points behind the start to the far endpoint.
Switched to atan2 (Wikipedia δ_at) in Rust + Python; behind-start now clamps
to the start. Production offline snap remains planar equirectangular.

## 2026-12-13 — Vincenty research reinforces ADR-0017 option D deferral

Self-contained WGS84 Vincenty vs mean-sphere haversine
(`benchmarks/haversine_vs_vincenty.py`): regional relative error ~0.1–0.4%;
transatlantic abs Δ≈15 km. Ranking stays haversine until a profiled product
need exists.

## Rejected

- Caching the Postgres rate-limit counter in process. ADR-0015 keeps the counter in Postgres so workers share one count. A local cache would under-count across processes. Not implemented.
- Running the coverage database test against the pilot. `truncate_canonical` would erase it.
- Replacing coverage XYZ cells with geohash based on DE cardinality alone.
