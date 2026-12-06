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

## 2026-12-06 real data

Docker Desktop engine 29.8.0 was started. Dev PostGIS on 127.0.0.1:55432 holds the M5 pilot (51,246 entities). Deploy PostGIS on 55433 is a separate 21 MB empty database and was not used for the rebuild. Migrations 0015–0022 applied to the dev database; entity count stayed 51,246.

ADR-0016 rebuild of `rel-m5-pilot-01`: workflow `5f596b0a-fd99-4858-8e1d-e1a0f8cfddd8`, 9 bins, 459 tiles z0–7, archive sha256 `370230ba02d8013b1c094d9b652d0f1ed5915cce7cc8b4340804fc583d0527d9`, 415 s, sampled peak worker RSS 255 MB, 0 geometry rejections. Previous tileset retired, file kept. Details in `benchmarks/RESULTS_M9.md` §17.

Search coverage index at zoom 6: 51,246 points, 0 out of range. In-process search sample is in that section. HTTP `load_m9.py` NOT RUN (port 8080 in use; `/proc` sampler).

No new source was acquired or promoted.

Source bundle: `python scripts/package_source.py` writes `dist/meridian-source.zip` and a sibling `.sha256` file. The zip is gitignored. Rebuild it after the docs commit; the checksum in chat is for that rebuild, not a committed artifact.
