# ADR-0014 — Unified public API gateway (single FastAPI transport)

- **Status:** proposed
- **Date:** 2026-12-04
- **Decision owner:** Meridian architecture (GEO-0010)

## Context

Meridian currently runs four independent FastAPI services on separate
ports: tile (:8787), search/geocoding (:8790), routing (:8791),
raster (:8792). M8 requires a coherent public provider surface —
developers must not need to know four localhost ports, and public
access needs authentication, rate limiting, usage metering, a
consistent error model, and OpenAPI documentation.

Candidates evaluated:

- **API gateway process (FastAPI + httpx proxy)**: one public origin
  terminates TLS/CORS/auth/rate-limit, forwards to internal services
  over loopback. Reuses the existing stack; zero new infrastructure;
  each domain service stays independently testable and restartable.
- **Reverse proxy only (nginx/Caddy)**: solves routing but not auth,
  rate limits, usage metering, or a unified OpenAPI contract.
- **Merge all services into one app**: largest blast radius; couples
  unrelated failure domains; contradicts the service-boundary design
  already proven.
- **External gateway (Kong/Envoy/APISIX)**: new infra dependency,
  operational weight unjustified at developer-preview scale.

## Decision

Implement `meridian.gateway`: a single FastAPI application that owns
the public `/v1` namespace and proxies domain families to the internal
services:

- `/v1/system/*` — gateway-owned health/readiness/capabilities/version.
- `/v1/tiles/*` → tile service (`/tiles/*`, archive, dynamic MVT).
- `/v1/search/*`, `/v1/geocode/*`, `/v1/autocomplete` → search service.
- `/v1/routing/*` → routing service.
- `/v1/raster/*` → raster service.
- `/v1/data/*` → gateway-owned dataset/release/artifact catalogue
  reading only published/activated tables.
- `/v1/styles/*` → style catalogue (documents served from repo).

Proxying is path-prefix + method forwarding via httpx with explicit
timeouts, streaming bodies for tile/archive payloads, request-id
propagation, and normalized error mapping (upstream 4xx/5xx preserved
as status; bodies sanitized to the public error model — no stack
traces, locators, or internal paths).

Public contracts are versioned under `/v1`; internal service paths are
unchanged (no breaking changes to existing consumers).

## Consequences

- One deployable public origin; internal ports stay private.
- Auth/rate-limit/usage enforced once at the edge (ADR-0015).
- Gateway adds a hop (~1–5 ms loopback) — acceptable; measured in M8
  benchmarks.
- OpenAPI: gateway emits its own spec for owned routes plus curated
  schema stubs for proxied families; contract tests verify parity.
- Service isolation preserved: raster outage returns honest 503 for
  `/v1/raster/*` only.

## Risks

- Proxy must not buffer large PMTiles/archive responses — streaming
  required; covered by tests.
- Double CORS handling — CORS terminates at the gateway only;
  internal services keep permissive dev CORS but are not public.
