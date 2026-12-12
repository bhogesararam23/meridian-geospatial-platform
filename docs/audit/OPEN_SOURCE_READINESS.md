# Open-source readiness

**Purpose:** Say what an outsider can rely on after the 2026-12-13 public-files pass.

**Last verified:** 2026-12-13. Application behaviour was not changed except `scripts/check_docs.py`, which now warns when no root licence file exists.

## Ready

- Current technical record: `docs/current/`.
- First-run checks that do not need the pilot: `docs/public/GETTING_STARTED.md`. Those unit tests were run: 10 tests, OK.
- Dataset cards and the admission table: `docs/licensing/DATASETS.md`. OSM stays quarantined. Rejected cards stay rejected.
- Decision process: `docs/public/GOVERNANCE.md` and `AGENTS.md`.
- Vulnerability reports: `SECURITY.md` (GitHub private advisories). No security email was invented.
- Citation of the software commit: `CITATION.cff`. Dataset citations stay on the source cards.
- Issue templates for bugs, features, and data sources.
- CI already runs `scripts/check_docs.py` and the canonical suite against `meridian_test` (`.github/workflows/canonical-quality.yml`).

## Not ready

- There is no root `LICENSE`. The repository is public on GitHub, which is not a licence grant. `docs/licensing/SOFTWARE.md` is the gap statement. A licence file needs the copyright holders.
- `e2e/package.json` says `ISC`. That does not license the rest of the tree.
- No Git tag and no stability claim. `CHANGELOG.md` says so.
- No named response-time or maintainer rota.
- The local pilot database, PMTiles, and routing edges are not a redistributable data product in Git.
- `census-tiger-line` SPDX `CC0-1.0` was not re-verified against the Census copyright FAQ in this pass. The card's `licence_url` is a code-list page.

## Checks run

```text
python -m unittest tests.test_gateway_touch tests.test_coverage_attribution tests.test_release_bounded tests.test_tile_spool tests.test_release_stream
```

10 tests, OK.

```text
python scripts/check_docs.py
```

0 errors. Warnings include the missing root licence and older documents that contain the marker TBD.
