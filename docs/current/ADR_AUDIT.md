# ADR header versus code

**Purpose:** Record whether each ADR file's status line matches the implementation. Headers were not edited. Changing a status line would claim an acceptance authority this audit does not have.

**Last verified:** 2026-12-13.

| ADR | Header | What the code does |
| --- | --- | --- |
| ADR-0001 | accepted for the separation; schema details proposed | Tables in `0001_canonical_core.sql` are the schema that shipped. |
| ADR-0002 | proposed | `entity_id`, `public_id`, and `external_identifier_mappings` exist. |
| ADR-0003 | proposed | Assertions carry `valid_from`, `valid_to`, `recorded_at`, `superseded_at`. |
| ADR-0004 | proposed | `geometry_versions.geom` is `geometry(Geometry, 4326)`. |
| ADR-0005 | partially decided; physical partition deferred | No H3 or S2 partition of canonical tables. |
| ADR-0006 | proposed | Postgres+PostGIS is the operational store. Object storage holds artifacts. |
| ADR-0007 | accepted | `meridian/workflow/` plus proposal and policy modules. |
| ADR-0008 | proposed; legal questions gate details | The release gate enforces the isolation rule anyway. |
| ADR-0009 | proposed | No inference runtime in `meridian/`. |
| ADR-0010 | proposed | MVT encode and PMTiles write/read are implemented. |
| ADR-0011 | accepted | `renderer/` is TypeScript and WebGL2. |
| ADR-0012 | accepted | Search is Postgres-native. |
| ADR-0013 | accepted | In-process A* over Postgres edge rows. |
| ADR-0014 | proposed | `meridian/gateway/server.py` is the public `/v1` process. |
| ADR-0015 | proposed | API keys, scopes, and `api_rate_counters` are implemented. |
| ADR-0016 | accepted for tile reads only | `meridian/tile/spatial.py`. Does not partition canonical tables. |
| ADR-0019 | accepted (policy) | Native kernels keep-opt-in/sunset; product `Dockerfile` excludes Rust/Go; CI `check_native_kernels_image.py`. |

An ADR that says proposed can still be the behaviour of the code. The next engineer should not "implement the ADR" a second time without reading the module named above.
