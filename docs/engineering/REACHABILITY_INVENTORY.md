# Meridian module reachability (#61)

The platform carries many research/plan/gate modules that never sit on a path
from a runtime entrypoint. They are not “dead code” by static import alone —
many are imported only from `tests/` — but they do not affect what the CLI or
serving processes can do until wired.

## Entrypoints

Static analysis seeds the graph from:

- `meridian.__main__` / `meridian.cli`
- `meridian.gateway.server`
- `meridian.search.server`
- `meridian.routing.server`
- `meridian.tile.server`
- `meridian.raster.server`

Imports are resolved with the AST (including nested function bodies). The
script also scans `tests/`, `scripts/`, and `benchmarks/` for **importer**
counts. Dynamic `importlib` / `__import__` uses are listed as hints only; they
do not add edges.

## Commands

```text
python scripts/reachability_inventory.py              # summary
python scripts/reachability_inventory.py --json       # full inventory
python scripts/reachability_inventory.py --check      # CI policy gate
```

CI fails when a module is **unreachable from the entrypoints above** and has
**zero non-test importers**, unless its dotted name is listed in
`scripts/reachability_allowlist.txt`. Adding a new orphan plan module without
wiring or updating the allowlist should fail the build.

To refresh the baseline allowlist after disposition work (not routine):

```text
python scripts/reachability_inventory.py --write-allowlist scripts/reachability_allowlist.txt
```

## Disposition (out of scope for the inventory script)

For each unreachable package cluster, choose one of: wire into CLI/service with
an end-to-end test, move under `research/` outside the wheel, or delete. GEO-0014
tracks the campaign; do not mass-delete before regenerating this inventory at
HEAD.