# ADR-0015 — API key authentication + Postgres-backed rate limiting

- **Status:** proposed
- **Date:** 2026-12-04
- **Decision owner:** Meridian architecture (GEO-0010)

## Context

M8 requires real API access control: key issuance, secure storage,
scopes, expiry, revocation, rotation, per-key rate limits, and usage
records — plus abuse resistance that works across multiple API
workers. Candidates:

- **Postgres-backed counters** (`api_rate_counters` fixed-window rows,
  `INSERT ... ON CONFLICT DO UPDATE`): atomic increments, shared
  across workers, no new infrastructure, consistent with the
  Postgres-everywhere architecture (ADR-0012 precedent).
- **Redis**: faster, but adds a stateful service to every deployment;
  unjustified at developer-preview scale; can be revisited if measured
  bottlenecks appear.
- **Process-local counters**: incorrect under multi-worker deploys —
  rejected.
- **JWT/OAuth**: heavier than needed for a self-hosted developer
  preview; API keys match the operator model (issue → distribute →
  revoke).

## Decision

- Keys: `mrk_<scope-prefix>_<32-byte base64url>` high-entropy secrets.
  Only `sha256(key)` is stored (`api_keys.key_hash`); prefix + last4
  stored for identification. Raw secret returned once at issuance.
- Scopes: `map:read` (tiles/styles/raster), `search:read`,
  `geocode:read`, `routing:read`, `data:read`. Route families enforce
  their scope; system health is unauthenticated.
- Expiry (`expires_at`) and revocation (`revoked_at`) checked per
  request; `last_used_at` updated throttled.
- Rate limit: fixed-window counters in Postgres keyed by
  (key_id, endpoint_family, window_start); per-key configurable
  `rate_limit_rpm` (default 600). 429 + `Retry-After`.
- Usage: `api_usage_events` rows (key_id, family, status, duration_ms,
  ts) — bounded by partitioning later if volume demands; dev-grade
  honest accounting, no PII.
- Bootstrap: operator CLI (`meridian apikey create`) and env bootstrap
  key; no anonymous key creation.

## Consequences

- No new infrastructure; works identically single- or multi-worker.
- Fixed windows allow 2× burst at boundaries — documented; sliding
  window is a later refinement if needed.
- Hash-only storage means key recovery is impossible by design.

## Publishable keys (#14)

Browser keys in `config.js` are world-readable. They MUST:

- use read-only scopes only (`map:read`, `search:read`, `geocode:read`,
  `routing:read` — never a write/admin capability);
- set `api_keys.allowed_origins` (exact `https://host[:port]` strings);
  the gateway matches `Origin`, else the origin of `Referer`;
- optionally set `daily_quota` (UTC day, counted from `api_usage_events`).

Empty `allowed_origins` remains the operator/secret-key class (scripts,
CLI). Origin headers are spoofable outside a browser; this is a
casual-abuse control, not a cryptographic binding.

## Risks

- Per-request DB writes for rate counters add ~1 query per request —
  mitigated by single upsert; measured in benchmarks.
- Usage table growth — bounded retention job documented as ops task.
