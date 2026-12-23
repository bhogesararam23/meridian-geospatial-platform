# ADR header versus code

**Purpose:** Record whether each ADR file's status line matches the implementation. Under #40 the headers were normalized to the single `- **Status:** <word>` bullet format with qualifiers moved to `- **Scope:**`; no `proposed`↔`accepted` flips were made, because that requires owner authority. The one vocabulary change is ADR-0005: `partially decided` → `deferred`, matching its own Decision section ("Deferred with binding evaluation criteria"; "Still deferred: physical table partitioning").

**Last verified:** 2026-12-22.

| ADR | Header | What the code does |
| --- | --- | --- |
| ADR-0001 | accepted (scope: separation decision only; schema details proposed) | Tables in `0001_canonical_core.sql` are the schema that shipped. |
| ADR-0002 | proposed | `entity_id`, `public_id`, and `external_identifier_mappings` exist. |
| ADR-0003 | proposed | Assertions carry `valid_from`, `valid_to`, `recorded_at`, `superseded_at`. |
| ADR-0004 | proposed | `geometry_versions.geom` is `geometry(Geometry, 4326)`. |
| ADR-0005 | deferred (scope: blocking decided; physical partitioning deferred) | No H3 or S2 partition of canonical tables. |
| ADR-0006 | proposed | Postgres+PostGIS is the operational store. Object storage holds artifacts. |
| ADR-0007 | accepted (scope: orchestration binding, GEO-0005) | `meridian/workflow/` plus proposal and policy modules. |
| ADR-0008 | proposed (scope: policy direction agreed; legal questions gate details) | The release gate enforces the isolation rule anyway. |
| ADR-0009 | proposed | No inference runtime in `meridian/`. |
| ADR-0010 | proposed | MVT encode and PMTiles write/read are implemented. |
| ADR-0011 | accepted | `renderer/` is TypeScript and WebGL2. |
| ADR-0012 | accepted | Search is Postgres-native. |
| ADR-0013 | accepted | In-process A* over Postgres edge rows. |
| ADR-0014 | proposed | `meridian/gateway/server.py` is the public `/v1` process. |
| ADR-0015 | proposed | API keys, scopes, and `api_rate_counters` are implemented. |
| ADR-0016 | accepted (scope: tile-build processing only) | `meridian/tile/spatial.py`. Does not partition canonical tables. |
| ADR-0017 | proposed (scope: advisory; constants unchanged until accepted) | Both radii still in use: `6_371_000.0` (search/`meridian-geo`) and `6_371_008.8` (routing). |
| ADR-0018 | proposed | No partitioned road-graph artefacts shipped; DE-scale single graph only. |
| ADR-0019 | accepted (scope: policy only) | Native kernels keep-opt-in/sunset; product `Dockerfile` excludes Rust/Go; CI `check_native_kernels_image.py`. |

An ADR that says proposed can still be the behaviour of the code. The next engineer should not "implement the ADR" a second time without reading the module named above.

## Owner decision queue (#40)

These statuses require an explicit owner accept/reject; agents must not flip them:

- **Proposed, implemented in code:** ADR-0002, ADR-0003, ADR-0004, ADR-0006, ADR-0008, ADR-0010, ADR-0014, ADR-0015.
- **Proposed, awaiting review:** ADR-0009, ADR-0017, ADR-0018.
- **Accepted without recorded owner evidence:** ADR-0019 (tracked in #149).
- **Partial:** ADR-0005 — `deferred` for physical partitioning; the candidate-generation blocking sub-decision is recorded in the ADR body.
