# GEO-0012 worklog

## 2026-12-06

Started at `ffaf1d0` on `main`, even with `origin/main`.

Product shell, autocomplete wiring, place card, directions alternatives, coverage copy, and recent searches: `97bf3d6`.

`node --test test/place.test.mjs` in `renderer/`: 6 passed.

`node --check src/main.js`: passed.

Autocomplete responses now include `coordinate` when the search document has a point (`ST_X`/`ST_Y`). Search server tests were **NOT RUN** (no `MERIDIAN_PG_PASSWORD`).

`python -m pytest tests -q` was **NOT RUN** as a full suite in this task. Renderer visual tests and `e2e/run.mjs` were **NOT RUN** (they need Chromium plus a live gateway).

No dataset was acquired or promoted.

Source bundle: `python scripts/package_source.py` writes `dist/meridian-source.zip` and a sibling `.sha256` file. The zip is gitignored. Rebuild it after the docs commit; the checksum in chat is for that rebuild, not a committed artifact.
