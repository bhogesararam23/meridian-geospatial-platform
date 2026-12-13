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

## Known gaps

- Turn restrictions not encoded.
- Python `objective=shortest` still adds turn-penalty seconds unless patched —
  document as engine quirk (see DECISION_LOG).
- Each `edge-route-bin` invocation reloads the graph; keep-alive/FFI next.
