# GEO-0015 Execution Queue

Status: `queued` | `active` | `done` | `blocked`.

| ID | Workstream | Unit | Status | Commit |
|---|---|---|---|---|
| C05-01 | Phase 0 / C04 Gate | Fix `.dockerignore` excluding `scripts/render_browser_config.py` + regression test | done | `774c312` |
| C05-02 | Phase 0 | Create durable `GEO-0015` packet (7 files) & tracking issue [#144](https://github.com/bhogesararam23/meridian-geospatial-platform/issues/144) | done | `b74eae2` |
| C05-03 | Workstream E (#56) | Admission evidence correctness: `verification_status`, observation vs decision timestamps, rule version, rationale, staleness, fail-closed tests | done | `69954b4` |
| C05-04 | Workstream A | Regional expansion research across 9 global regions (primary-source verified) + ranked suitability report | done | `f0c56f5` |
| C05-05 | Workstream B | Register verified official datasets (`pdok-bestuurlijke-gebieden`, `usdot-nad`, `pdok-bgt` OGC endpoint) | done | `ac7acb2` |
| C05-06 | Workstream B | Reusable streaming OGC API Features adapter + `_fetch_bytes_pinned` fix + live PDOK NL acquisition | done | `9c7df23` |
| C05-07 | Workstream C + D | Canonical geographic completeness audit + 6-tier ER classification (no auto-merge on uncertain) | done | `14b1d2d` |
| C05-08 | Workstream D (#52) | Independent non-circular evaluation dataset (`fixtures/eval/independent_places_v1.json`) & evaluator | done | `b5d85f3`, `5e38478` |
| C05-09 | Workstream F + N | Verifiable `.mrregion` metadata (lineage, licence, coverage, temporal, compatibility) + `extract_package_safe` (zip-slip/bomb) | done | `f1e0574` |
| C05-10 | Workstream G | Multi-dimensional coverage intelligence (`exists`/`published`/`api_available`/`verified`/`incomplete`/`unavailable`) | done | `b417a06` |
| C05-11 | Workstream L + H | Public `/v1/data/datasets` transparency API enrichment (SPDX, permissions, verification, limitations, no internals) | done | `b417a06` |
| C05-12 | Workstream I + M | Renderer coverage/limitation UI (`describeCoverage`) + TypeScript SDK `DatasetInfo` transparency types | done | `469e801` |
| C05-13 | Workstream J | Freshness snapshot feature-level diff (`diff_geojson_snapshots`) + cadence staleness warnings (`evaluate_staleness`) | done | `69d44ac` |
| C05-14 | Workstream K | Repeatable multi-region benchmark harness (`benchmarks/bench_geo0015.py`) with CPU & peak heap measurements | done | `69d44ac` |
| C05-15 | Phase 7 / N | Adversarial technical & rights review (`REVIEWS.md`), ledger/handoff/status update, and CI verification | active | *(this commit)* |
