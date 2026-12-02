# ADR-0011 — Original renderer: TypeScript/JavaScript + WebGL2, no Rust/WASM for the prototype

- **Status:** accepted
- **Date:** 2026-12-02
- **Decision owner:** Meridian architecture (GEO-0006 / M4)
- **Related tasks:** GEO-0006 Workstream H; ADR-0010 (tile formats)

## Context

GEO-0006 requires an *independently implemented* renderer prototype that
consumes Meridian PMTiles/MVT artifacts — MapLibre GL JS is the
interoperability reference, not the engine. The task asks to evaluate a
Rust/C++ path (browser compatibility, native potential, GPU
integration, WebAssembly viability, MVT ecosystem, memory management,
tooling, maintainability) and record the actual decision.

## Options considered

### Option A — Rust core compiled to WebAssembly, WebGL2 (or WebGPU) bindings
Strong memory safety and a good MVT ecosystem (`mvt` crate). Costs:
requires a Rust toolchain plus `wasm-bindgen`/`wasm-pack` and a C
linker/`rustup target wasm32` environment; debugging across the
WASM boundary is materially slower; iteration speed for a prototype is
poor. A native (non-browser) build would additionally need platform
GPU bindings (wgpu), doubling the surface.

### Option B — C++ core via Emscripten to WASM + WebGL2
Same WASM costs as A plus a heavier toolchain (emscripten SDK, clang).
No MVT-ecosystem advantage over A.

### Option C — TypeScript/JavaScript + WebGL2, hand-rolled MVT/PMTiles decoders
Plain ES modules, zero build step, runs in any modern browser.
Independent implementation is genuine: we wrote our own protobuf wire
reader, MVT geometry decoder, PMTiles v3 directory reader and style
expression evaluator — verified against `mapbox_vector_tile` /
`pmtiles` Python outputs and the spec, not wrapped libraries.
One small vendored dependency (`earcut`, ISC licence, Mapbox) is used
only for polygon triangulation — a well-tested computational-geometry
kernel, not a renderer.

## Decision

**Option C** for the prototype. The renderer core lives in
`renderer/src/` as dependency-light ES modules:

- `pb.js` — protobuf wire reader (varint/length-delimited only)
- `mvt.js` — MVT decoder (layers, keys/values, geometry command stream)
- `pmtiles.js` — PMTiles v3 reader over a `getBytes(offset,len)` source
  (HTTP Range in browser, fs in Node tests)
- `mercator.js` — Web-Mercator unit-space tile math
- `style.js` — Meridian Style Spec v1 validation + expression eval
- `glyphs.js` — hand-authored 5x7 public-domain bitmap font atlas
  (no third-party font file, no glyph service)
- `geometry.js` — MVT -> triangles/segments/points via earcut
- `engine.js` — WebGL2 renderer: fill/line/circle/symbol layers,
  zoom-interpolated paint, label collision, tile cache, diagnostics

## Rationale

1. **Environment reality:** no Rust/clang/emcc toolchain exists in this
   development environment; installing and validating a WASM pipeline
   would have consumed the milestone without improving the deliverable.
2. **Prototype fitness:** the risky parts are *correctness* (MVT/PMTiles
   decoding, tile math, style eval, geographic edge cases) — all
   testable in Node without a GPU. WebGL2 in the browser is the same
   API surface a WASM port would target.
3. **Honest independence:** the requirement is an independently
   developed renderer, not a specific language. A from-scratch JS
   decoder+renderer satisfies it; wrapping MapLibre would not.
4. **Path preserved:** the module boundaries (decode → unit-space
   geometry → style → GPU buffers) are language-agnostic. If profiling
   later shows decode/emission is the bottleneck, `mvt.js`/`pmtiles.js`/
   `geometry.js` are small enough to port to Rust/WASM behind the same
   interfaces without touching the engine or style contract.

## Consequences

- Positive: zero-build browser demo; Node-runnable unit + golden tests
  against real artifacts; fast iteration; no licence encumbrance beyond
  ISC-licensed earcut (vendored with licence text).
- Trade-offs: JS is slower than WASM for hot decode loops — acceptable
  at prototype scale (measured: full NE admin-0 z0-5 pyramid decodes in
  ms per tile); single-threaded decode (Web Workers are a documented
  future step, not required now).
- WebGPU deliberately not used: WebGL2 is universal; WebGPU adds an
  adapter/pipeline abstraction with no payoff at this scope.
- Polar matrices (arctic/antarctic) are NOT rendered by this prototype —
  the camera is Web-Mercator only. Polar tile correctness is covered by
  the Python-side matrix/geometry tests; renderer polar support is a
  documented M5+ item.

## Validation plan

- `renderer/test/*.test.mjs` — 24 node tests: MVT/PMTiles decode vs
  Python-generated fixtures, corrupt-input handling, style validation,
  expression eval, triangulation, and real-artifact decode of the NE
  pilot archive.
- Browser demo (`renderer/public/index.html`) renders the live
  tileset via HTTP Range; `compare.html` shows the same archive in
  MapLibre GL JS for side-by-side defect detection.

## Revisit conditions

- Decode/emission profiling shows JS is the bottleneck at target scale
  → port `mvt.js`/`pmtiles.js`/`geometry.js` to Rust→WASM.
- Polar rendering becomes a requirement → add matrix-aware camera +
  polar tile source (separate ADR).
- Text layout needs real fonts → revisit glyph strategy (still no
  commercial glyph service; a licensed open font file is acceptable).
