# Native kernel disposition (#63 / ADR-0019)

**Authority:** [ADR-0019](../../decisions/adr/ADR-0019-native-kernel-promotion-policy.md)  
**Purpose:** Per native component: `promote | keep-opt-in | sunset`, review-by date, and justifying evidence.  
**Product image:** experimental kernels are **excluded** from the default runtime `Dockerfile` until disposition is `promote`.

Legend:

| Disposition | Meaning |
| --- | --- |
| `promote` | Ships in the product image behind a documented feature flag; default-path CI required |
| `keep-opt-in` | Remains in-tree; env-flag only; not in product image; must re-review by date |
| `sunset` | Delete by the stated date unless an ADR amendment extends it |

## Disposition table

| Component | Disposition | Review-by / delete-by | Benchmark / evidence | Notes |
| --- | --- | --- | --- | --- |
| Offline shortest-path (Rust mrgbin keep-alive) | keep-opt-in | 2027-03-15 | `benchmarks/results/rust_router_vs_offline_de_2026-12-13.json`; `tests/test_offline_rust_optin.py` | ~4.5× warm DE; gateway not switched; `MERIDIAN_RUST_ROUTER` |
| Edge-fraction ALT / MRALT01 | keep-opt-in | 2027-03-15 | `de_edge_alt_mrgbin` JSON; bridge tests | Research wire; Dijkstra remains default |
| Node Dijkstra / bidirectional / CH research | keep-opt-in | 2027-03-15 | cargo + `test_ch_*` | Not production-wired |
| Rust sphere kernels (haversine, bearing, densify, PIP, webmerc, …) | keep-opt-in | 2027-03-15 | parity tests under `tests/test_*_parity.py`; haversine share JSON | FFI into ranking deferred |
| Place-name normalize (Rust) | keep-opt-in | 2027-03-15 | `tests/test_normalize_name_parity.py` | Match hot-path FFI deferred |
| MVT partition encode (Rust) | keep-opt-in | 2027-03-15 | `mvt_partition_dual_run` JSON | Cross-lang bytes differ; Python encode stays product |
| Raster NDVI / terrain / resample (Rust) | keep-opt-in | 2027-03-15 | ndvi / terrain / resample bench+parity | No FFI into COG product path |
| Polyline RDP simplify (Rust) | sunset | 2027-03-15 | `simplify_rdp_py_vs_rust` JSON (Rust 0.74× Shapely) | Delete Rust RDP path unless WASM/offline-without-GEOS need is written; Shapely retained |
| Go `meridian-hash` | keep-opt-in | 2027-03-15 | `tests/test_meridian_hash_parity.py` | Used by acquire experiments; Python hashlib retained |
| Go `meridian-acquire` worker | keep-opt-in | 2027-03-15 | `tests/test_acquire_go_worker.py`, `tests/test_acquire_go_engine.py`, archive parity | Policy/SSRF SoT remains Python `urlsafety.py` |
| Go SSRF / redirect transport checks | keep-opt-in | 2027-03-15 | `test_acquire_go_worker.test_check_url_refuses_loopback`; Python `test_pipeline` / `test_freshness_ssrf` | Not a second policy authority; conformance required before any promote |

## Machine-readable rows (CI)

Lines below are parsed by `scripts/check_native_kernels_image.py`. Format:

`component<TAB>disposition<TAB>date<TAB>evidence`

```
offline_rust_router	keep-opt-in	2027-03-15	rust_router_vs_offline_de + test_offline_rust_optin
edge_fraction_alt	keep-opt-in	2027-03-15	de_edge_alt_mrgbin
rust_graph_research	keep-opt-in	2027-03-15	cargo ch/bidirectional
rust_sphere_kernels	keep-opt-in	2027-03-15	tests/test_*_parity.py
rust_normalize_name	keep-opt-in	2027-03-15	test_normalize_name_parity
rust_mvt_encode	keep-opt-in	2027-03-15	mvt_partition_dual_run
rust_raster_kernels	keep-opt-in	2027-03-15	ndvi/terrain/resample parity
rust_rdp_simplify	sunset	2027-03-15	simplify_rdp_py_vs_rust 0.74x
go_meridian_hash	keep-opt-in	2027-03-15	test_meridian_hash_parity
go_meridian_acquire	keep-opt-in	2027-03-15	test_acquire_go_* + archive parity
go_ssrf_transport	keep-opt-in	2027-03-15	check_url loopback + Python urlsafety SoT
```

## Promotion gate (reminder)

No row may become `promote` until ADR-0019 promotion criteria are met, including
shipping behind a Dockerfile feature flag and product CI coverage. While zero
rows are `promote`, the product image must not contain native toolchains or
binaries.