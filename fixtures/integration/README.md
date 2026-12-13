# Integration fixtures (GEO-0014 / Campaign 04)

Tiny, deterministic, **lawful** inputs for the integration Compose stack.

## Rules

- Never load these into the pilot database (`meridian` on port **55432**).
- Target DB name must contain `test` (enforced by `scripts/integration_bootstrap.py`).
- Do not commit large binaries or restricted datasets.

## Contents

| File | Purpose |
| --- | --- |
| `places.geojson` | Hand-authored points near Wilmington, DE (synthetic labels; coordinates only). Public-domain style test geometry — not a government extract. |
| `manifest.json` | Fixture identity, licence note, expected counts. |

Full canonical ingest → release → tile → search activation is built incrementally in Campaign 04. Bootstrap first ensures migrate + API key + health.
