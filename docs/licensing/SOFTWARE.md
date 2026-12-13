# Software licensing inventory

**Purpose:** Say what licence the software in this repository actually has.

**Last verified:** 2026-12-13, commit `b368ff2` and the working tree after that documentation series.

**Authority:** This file does not choose a licence. There is no root `LICENSE` file. `pyproject.toml` has no `license` field. Nobody should treat Meridian source as MIT, Apache-2.0, GPL, or any other SPDX licence until a `LICENSE` file is added by someone with authority to license the copyright.

## What was checked

| Place | Result |
| --- | --- |
| Repository root | No `LICENSE`, `COPYING`, or `LICENCE` file. |
| `pyproject.toml` | Name `meridian`, version `0.1.0`, no licence field. Python `>=3.11`. |
| `sdks/python/pyproject.toml` | Not a substitute for the root package. Read that file before redistributing the SDK. |
| `e2e/package.json` | `"license": "ISC"`. That field applies to the npm metadata of `e2e/` only. It does not license `meridian/`, `renderer/`, or datasets. It may be an `npm init` default. It was not changed in this audit. |
| `renderer/package.json` | `"private": true`. No licence field. Dependency `earcut` is `^3.0.1`. |
| Git history authors | `git shortlog` shows `bhogesararam23` and `Ram Bhogesara`. That is authorship evidence, not a copyright assignment or a licence grant. |

## Dependencies

Pinned Python dependencies in `pyproject.toml`: `jsonschema==4.23.0`, `psycopg[binary]==3.2.9`, `shapely==2.1.2`. Optional extract extra: `pyarrow==24.0.0`, `pyshp==2.3.1`. Their licences are the upstream projects' licences, not Meridian's. This audit did not re-fetch each upstream licence text.

The renderer depends on `earcut`. Confirm that package's licence in `renderer/node_modules` or on its registry page before shipping a build. `node_modules` is not the source of truth in Git.

Machine-readable inventory of in-tree Rust/Go/npm/requirements pins:
`NATIVE_DEPENDENCY_INVENTORY.json` (regenerate with
`python scripts/native_dependency_inventory.py`). Includes crates `serde_json`
and `mvt` under `native/rust/meridian-geo`. Still not a Meridian root licence.

## What a missing licence means

Without a `LICENSE` file, people outside the copyright holders do not have an explicit grant to copy, modify, or redistribute the software. Publishing the GitHub repository does not by itself choose an open-source licence.

Dataset cards under `source-manifests/` do not license the Python code, and the software licence must not be applied to geographic data. See [DATASETS.md](DATASETS.md).

## Gap

A root licence can be added only by the copyright holders. Until then, contributors should not assume their patches will be relicensed, and downstream users should not ship Meridian as if it were under a named open-source licence.
