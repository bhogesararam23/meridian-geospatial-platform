# WASM geometry prep (browser)

**Status:** PROPOSED. No WASM module in-tree.

## Hypothesis

CPU-bound prepare steps (simplify, clip, project) in `meridian/tile/geom.py`
or future client-side editing could move to Rust→WASM workers without
replacing MapLibre/WebGL2 rendering.

## Preconditions (not yet met)

1. Profile renderer + any client geometry path; identify frames where JS
   CPU exceeds budget.
2. Prove the same kernel in `meridian-geo` (native) with parity tests.
3. Measure WASM instantiate + transfer cost vs work savings on realistic
   feature counts.
4. Keep TypeScript as the orchestration layer (no full frontend rewrite).

## Non-goals

- Replacing MapLibre or the custom WebGL2 shell wholesale.
- Shipping WASM solely to “use Rust in the browser.”
