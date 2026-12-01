# Work log — GEO-0002

## 2026-12-02 — Task start

- Verified `main` @ `a3d0af1` = remote; clean tree. Inspected `source-manifests/` (README only), `schemas/` (empty), `tests/` (empty), templates, DATA_AND_LICENSING_POLICY §3/§8/§9, ROADMAP M1.
- Plan: conceptual model → JSON schemas → stdlib validator → tests → provider records → dataset seeds (real, evidence-backed) → CI → status/handoff. Small commits on `main`, push+verify each.

## 2026-12-02 — Implementation complete

Commits (all pushed to `main`, remote SHA verified each time):

| Commit | Scope | Validation |
|---|---|---|
| `3f275d7` | Task packet + worklog + handoff | n/a |
| `6455083` | `docs/data/SOURCE_INTELLIGENCE_MODEL.md` — five concepts, lifecycle axes, evidence model | read-back |
| `3b0fafc` | `source-manifests/schema/*.schema.json` v1.0 | JSON parse OK |
| `30bd0b0` | `scripts/registry_check.py` validator | `python scripts/registry_check.py` → 0 errors on empty registry |
| `47ba12c` | `tests/test_registry.py` — 24 tests | `python -m unittest discover -s tests -v` → 24/24 PASS |
| `59554d6` | `docs/data/SOURCE_REGISTRY.md` + 12 provider records | `registry_check.py` → 0 errors |
| `3962b2c` | 14 dataset records + wm-geolab provider | `registry_check.py` → 13 providers, 14 datasets, 0 errors |
| `408f587` | `.github/workflows/registry-quality.yml` | YAML valid; CI runs on push |
| `3eececd`/`67d6073` | `.gitignore` fix (restored full file after accidental overwrite) | diff verified |

### Seed registry summary

- 13 providers, 14 datasets. Admission: 8 accepted, 3 accepted_with_restrictions, 1 candidate (hdx-cod-ab-global — upstream lineage unverified), 1 quarantined (overture-buildings — ODbL/OSM domain), 1 rejected (bhuvan-portal-data — redistribution prohibited).
- Domains: 11 open, 1 osm (evaluation_only), 1 restricted, 1 unclassified.
- Acquisition-eligible: 11.
- Geographies: US (3), GB (1), NL (1), AU (1), IN (2), global (5+), 113-country humanitarian set (candidate).
- Source classes covered: government national (US, GB, NL, AU, IN×2), intergovernmental (UN, ESA), academic (W&M geoLab), community/independent (Natural Earth, GeoNames, Overture).

### Honest limitations

- Licence verification is registry-level (terms pages read), not legal review — L1–L12 still gate publication.
- hdx-cod-ab-global kept as `candidate` because per-country upstream licences unverified (geoBoundaries issue #2452 evidence).
- Sentinel-2 `spdx_id` null (Copernicus legal notice has no SPDX id).
- PMGSY GODL-India uses `LicenseRef-GODL-India` (no SPDX id).
- Dataset `current_release.version` values are approximate where publishers don't version cleanly.
- `check_docs.py` still reports pre-existing TBD warnings; 0 errors.
