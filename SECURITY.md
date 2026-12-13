# Security

**Last verified:** 2026-12-13.

Meridian is unreleased software on `main`. There are no supported version tags and no promised response window.

## Report a vulnerability

Use GitHub private vulnerability reporting on `bhogesararam23/meridian-geospatial-platform` (Security → Advisories → Report a vulnerability). Do not open a public issue with exploit steps, credentials, or dumps.

There is no separate security email in this repository. Do not invent one.

## What not to commit

- `.env`, API keys, `MERIDIAN_PG_PASSWORD`, cloud keys.
- Database dumps and bulk geographic archives.
- The raw API key printed by `meridian apikey create` or by `benchmarks/load_m9.py`.

If a secret is already in Git history, deleting it from the latest tree does not remove it from old commits. Rotate the credential. Rewriting history is a separate decision and is not done from this file.

## What the software does

- Gateway `/v1` routes require a bearer key unless `MERIDIAN_GATEWAY_AUTH=off`.
- Rate limits and usage rows are stored in Postgres (ADR-0015).
- Admin routes (`/v1/admin/*`, `/v1/usage`, `/v1/raster/cache`) authenticate with `X-Admin-Token` matching `MERIDIAN_ADMIN_TOKEN` only; an API key is not required and is not a substitute.
- Acquisition URL checks live in `meridian/acquire/urlsafety.py`.

`MERIDIAN_GATEWAY_AUTH=off` is for a local process. Do not expose that setting on a shared network.
