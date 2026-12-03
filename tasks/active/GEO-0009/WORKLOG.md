# GEO-0009 Worklog

## 2026-12-03 — start
- Verified base: main @ 3a3f249 clean, pushed to origin.
- Read AGENTS.md, PROJECT_STATUS.md, ROADMAP.md, task packet.
- M6 state verified: routing engine/service/API live; Delaware TIGER
  graph active (167,746 nodes / 334,879 edges, 99.93% connected);
  route/matrix/isochrone/map-match verified on real data; 26 routing
  tests green on isolated meridian_test DB.
- GEO-0008 HANDOFF.md / REVIEWS.md / RESULTS_M6.md absent — to create.
- PROJECT_STATUS.md does not yet mention GEO-0008 — to update.
- DB safety: added meridian_test scratch DB; db_util warning added;
  formal refuse-non-scratch guard is workstream A.

## 2026-12-03 — workstreams A–D complete (M6 closeout)

- A: oneway 'unknown' honesty (migration 0011, TIGER, engine,
  direction-unknown warning, graph rebuilt 8bfb4d19); matrix virtual
  snap positions; isochrone seeded-origin + network_reachability
  disclosure; map-match Viterbi/HMM; tests/db_util scratch-DB guard +
  test_db_guard.py. Commit 454ef1c.
- B: renderer overlay contract (addOverlay/fitBounds) + Route panel
  (O/D from search, profile/objective, route line + A/B markers,
  maneuvers, warnings). Verified vs live API. Commit e67751d.
- C: offline packages — package.py export/verify/load (.mrgpkg.json.gz,
  sha256) + offline.py DB-free route/matrix/nearest/isochrone/
  map-match; real Delaware export 15.5 MB, route parity 13 m/84 km.
  Commit fd7079e.
- D: 3 adversarial review passes -> tasks/active/GEO-0008/REVIEWS.md
  (1.1 same-edge-oneway fixed b03747b, 3.1 deterministic export fixed,
  9 accepted+disclosed, 1 open-minor); HANDOFF.md; RESULTS_M6.md;
  PROJECT_STATUS.md updated. ADR-0013 already covers engine decision —
  no new ADR needed.
- Benchmarks (RESULTS_M6): route 45km 1.43s warm; matrix 5x5 7.9s;
  isochrone 15min 0.64s; map-match 20pt 8.0s; offline load 8.1s.
