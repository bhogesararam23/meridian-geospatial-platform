# GEO-0012 worklog

## 2026-12-06

Started at `ffaf1d0` on `main`, even with `origin/main`.

Product shell, autocomplete wiring, place card, directions alternatives, coverage copy, and recent searches: `97bf3d6`.

`node --test test/place.test.mjs` in `renderer/`: 6 passed.

`node --check src/main.js`: passed.

Autocomplete responses now include `coordinate` when the search document has a point (`ST_X`/`ST_Y`). Search server tests were **NOT RUN** (no `MERIDIAN_PG_PASSWORD`).

`python -m pytest tests -q` was **NOT RUN** as a full suite in this task. Renderer visual tests and `e2e/run.mjs` were **NOT RUN** (they need Chromium plus a live gateway).

## 2026-12-06 later

`181c011` — controls bind before tiles load; drag threshold; route overlay replacement; saved places and routes; share links. Mock journey `node e2e/mock_journey.mjs`: PASS (no tileset search, suggestion, save place, alternative summary 1.8 km without extra overlays, save route, coverage wording, 390px width).

`5bde571` — source zip no longer drops `meridian/archive`. `python -m unittest tests.test_package_source`: PASS.

Renderer `node --test`: 66 passed.

NOT RUN: live gateway E2E, `python -m pytest` full suite, Docker deploy, ADR-0016 pilot rebuild, `benchmarks/load_m9.py`. Reason: no Docker daemon and no `MERIDIAN_PG_PASSWORD`. No geographic data was promoted.

Source bundle: `python scripts/package_source.py` writes `dist/meridian-source.zip` and a sibling `.sha256` file. The zip is gitignored. Rebuild it after the docs commit; the checksum in chat is for that rebuild, not a committed artifact.
