# Source Registry — Operator Guide

**Status:** M1 baseline (GEO-0002) + GEO-0003 expansion. Machine-readable records live in `source-manifests/`; concepts in `docs/data/SOURCE_INTELLIGENCE_MODEL.md`; rights rules in `docs/data/DATA_AND_LICENSING_POLICY.md`.

## Current inventory (as of GEO-0003)

Run `python scripts/registry_check.py` for authoritative counts. Snapshot:

- 22 providers, 23 datasets.
- Admission: 10 `accepted`, 7 `accepted_with_restrictions`, 2 `candidate` (incl. `hdx-cod-ab-global`, `ibge-malhas-territoriais`), 2 `quarantined` (`overture-buildings`, `osm-planet` — both `osm` domain), 2 `rejected` (`bhuvan-portal-data`, `gadm-boundaries`).
- Licence domains: 17 `open`, 2 `osm`, 2 `restricted`, 2 `unclassified`.
- 17 datasets acquisition-eligible.
- New in GEO-0003: `worldpop-global2` (CC BY 4.0), `gebco-2026-grid` (public domain + no-navigation restriction), `whosonfirst-places` (CC0; accepted_with_restrictions pending per-kind OSM-lineage check), `nasadem` (LP DAAC terms; accepted_with_restrictions pending ASTER GDEM v2 upstream check), `bkg-basemap-de` (dl-de/by-2.0), `gsi-japan-demtile` (PDL 1.0, attribution + L6 application gate), `gadm-boundaries` (rejected — non-commercial), `osm-planet` (quarantined — ODbL), `ibge-malhas-territoriais` (candidate — licence unconfirmed).

## Layout

```
source-manifests/
  schema/source-provider.schema.json   # structural contract (JSON Schema 2020-12)
  schema/dataset-card.schema.json
  providers/<provider_id>.json         # one file per source provider
  datasets/<dataset_id>.json           # one file per dataset
```

- `provider_id` / `dataset_id` are lowercase slugs and must equal the filename.
- Unknown top-level fields are rejected except `x_`-prefixed extension fields (schema evolution path).
- `schema_version` is `"1.0"`; bump deliberately and migrate records.

## Adding or updating a record

1. Read the schema file and an existing record of the same kind.
2. Create/edit the JSON file; `dataset_id` must match the filename.
3. Attach `evidence[]` entries: `{url, supports, checked_at, result}` — evidence is per-claim.
4. Set `dates.discovered` (first registration) / `licence_evaluated` honestly.
5. Run `python scripts/registry_check.py` — must exit 0.
6. Commit with `feat(GEO-XXXX): registry — <change>` on your task branch (or `main` only under the permanent direct-main policy), and push.

## Lifecycle transitions

Evaluation axis: `discovered → under_evaluation → verified | rejected`.
Admission axis (policy §9 vocabulary): `candidate → accepted | accepted_with_restrictions | quarantined | rejected → deprecated`.

Fail-closed rules enforced by `scripts/registry_check.py`:

- `accepted`/`accepted_with_restrictions` require `licence.verification.status == "verified"` **and** ≥1 evidence entry with `result: "ok"` supporting `"licence"`.
- `accepted_with_restrictions` requires non-empty `licence.restrictions[]`.
- `evaluation_only: true` records (e.g. OSM-derived) can never be acquisition-eligible.
- `licence_domain` `restricted`/`unclassified` cannot be acquisition-eligible.
- Conflicting licence evidence → `quarantined`, never a guess.
- Portal/platform licence is never inherited by hosted datasets — each dataset's licence block must be evidenced at its own scope.

Only `accepted` and `accepted_with_restrictions` are acquisition-eligible. Metadata being `verified` does **not** imply permitted use is verified — the licence block carries its own verification state.

## Validation

```bash
python scripts/registry_check.py          # validate + summary (exit 1 on errors)
python scripts/registry_check.py --json   # machine-readable report
python -m unittest discover -s tests -v   # test suite (offline)
```

CI: `.github/workflows/registry-quality.yml` runs both on pushes/PRs. All checks are offline — no dataset site is fetched.

## Quarantine and retirement

- Ambiguous/conflicting/missing rights → set `admission_status: "quarantined"` with a `notes`/`x_` field or commit message explaining why; preserve evidence.
- Superseded/discontinued upstream → `deprecated`; keep the record for lineage.
- Re-evaluation appends new evidence entries; never delete old ones (append-only evidence history).

## Migration path

Records are self-contained JSON keyed by stable IDs. A future DB migration maps each file to a row (or normalizes fields) without changing `provider_id`/`dataset_id`/`schema_version` semantics.
