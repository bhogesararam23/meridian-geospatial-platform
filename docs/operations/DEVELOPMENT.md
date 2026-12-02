# Development Environment & Operations (M2 / GEO-0004)

## Setup

```bash
cp .env.example .env          # set MERIDIAN_PG_PASSWORD (local dev only)
docker compose up -d          # postgis/postgis:16-3.4 on 127.0.0.1:55432
python -m meridian db migrate # apply migrations (checksum-verified)
python -m unittest discover -s tests
```

Port 55432 avoids colliding with other local Postgres instances; change
`MERIDIAN_PG_PORT` in `.env` and compose together if needed.

## Commands

| Command | Purpose |
|---|---|
| `python -m meridian db migrate` | apply pending migrations |
| `python -m meridian db status` | migration status + PostGIS version |
| `python -m meridian extract <file> --dataset-id D --licence-domain L [--adapter csv --lon-column .. --lat-column ..]` | staging extraction |
| `python -m meridian propose <spec.json> --idempotency-key K` | submit proposal |
| `python -m meridian decide <proposal_id>` | policy decision + apply |
| `python benchmarks/bench_canonical.py` | benchmarks → `benchmarks/RESULTS_M2.md` |

## Backup & restore

```bash
# backup
docker exec meridian-geospatial-platform-postgis-1 \
  pg_dump -U "$MERIDIAN_PG_USER" "$MERIDIAN_PG_DB" > meridian-$(date +%F).sql

# restore: fresh volume, start container, load dump, then
python -m meridian db migrate   # schema_migrations rows are in the dump;
                                # runner verifies checksums, applies nothing new
```

Point-in-time recovery requires WAL archiving — not configured in dev;
recorded as a production-readiness gap.

## Observability

- `meridian/observability.py`: JSON structured logs (stderr), correlation
  IDs via contextvars, `MERIDIAN`-namespaced counters/timings,
  `health_check(conn)`.
- Metrics emitted: `proposal.{accept|reject|quarantine}`,
  `proposal.{type}.{decision}`, `extraction.runs.*`,
  `extraction.records_*`.
- Query inspection: `policy_decisions.checks_run` stores every check
  result; `extraction_runs.warnings/error` store run diagnostics;
  `change_events` is the canonical audit trail.

## Testing

- DB tests skip loudly (unittest SKIPPED with reason) when PostGIS is
  unreachable — set `MERIDIAN_PG_*` env vars. They are never silently
  skipped in CI (service container provides PostGIS).
- `tests/db_util.truncate_canonical` resets state between tests.
- All fixtures synthetic; no external data portals required.
