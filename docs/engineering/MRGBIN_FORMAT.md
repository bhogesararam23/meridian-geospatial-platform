# MRGBIN01 — compact edge graph for Rust routing

**Status:** Implemented (research / offline). Not a production serve path.

## Purpose

Load Delaware-scale graphs into `meridian-geo` without multi-hundred-MB JSON
on stdin. Python exports from `.mrgpkg.json.gz`; Rust routes via
`edge-route-bin`.

## Layout (little-endian)

| Field | Size |
| --- | --- |
| magic `MRGBIN01` | 8 |
| `node_count` u32 | 4 |
| `edge_count` u32 | 4 |
| per edge: id u64, from u32, to u32, length_m f64, oneway u8, pad 3, road_class [8], maxspeed_kmh f64 | 44 |

`oneway`: 0=no/unknown (both), 1=forward, 2=reverse.  
`maxspeed_kmh`: IEEE NaN when absent.  
Node ids in the file are dense `0..node_count-1` (remapped from package ids).

## Evidence (2026-12-13)

- Export DE package: 167,746 nodes / 334,879 edges → 14,734,692 bytes (~2.9 s write).
- Six OD pairs (shortest, Python `turn_penalty_s` patched to 0): **max Δ 0 m**.
- Results: `benchmarks/results/edge_route_parity_de_corridor_2026-12-13.json`.

## Server mode

`meridian-geo edge-route-bin-server --graph g.mrgbin` loads once, prints
`{"ready":true,"edges":N}`, then answers one JSON query per stdin line until
`quit` / EOF. Use this for multi-OD benches so the 14 MiB DE graph is not
reloaded per query.

## Known gaps

- Turn restrictions: Rust `EdgeGraph` supports **absolute** triple bans
  `(via, in_edge_id, out_edge_id)` in-memory. Optional JSON sidecar via
  `--restrictions` on `edge-route-bin` / `-server`
  (`[[via,in,out,kind],...]` or `{"restrictions":[...]}`). Not embedded in
  `MRGBIN01` bytes (would be `MRGBIN02`). DE package currently has zero
  restrictions. Bearing-aware kinds need node coordinates.
- Python shortest turn-penalty mix was fixed (`_turn_penalty`); fastest unchanged.
- FFI / in-process embedding still future work.

## Connectivity QC

`meridian-geo graph-connectivity --graph g.mrgbin` reports undirected
union-find components (physical islands). Add `--directed` / `--scc` for
iterative Tarjan SCCs on the oneway-respecting adjacency (detects one-way
islands). DE active package (2026-12-13): undirected and SCC sizes match
(36 components; largest ≈99.93%) — see `benchmarks/results/de_graph_scc_*.json`.

`meridian-geo graph-degrees --graph g.mrgbin` summarizes directed in/out
degrees (sinks/sources/isolates/through). DE active: `directed_arcs == 2×edges`
(all edges bidirectional in this package), sinks=sources=0 — see
`benchmarks/results/de_graph_degrees_*.json`.
