# GEO-0010 — M8 Public API Gateway

Public, versioned `/v1` transport unifying vector tiles, search,
geocoding, routing and raster services behind one origin with API-key
auth, scopes, rate limiting and usage metering.

## Spec sources
- `decisions/adr/ADR-0014-public-api-gateway.md` — gateway architecture
- `decisions/adr/ADR-0015-api-keys-and-rate-limiting.md` — auth/RL design
- `docs/architecture/PUBLIC_API.md` — operator-facing contract

## Acceptance (self-derived from ADRs; no separate packet file existed)
- [x] Single FastAPI app owning `/v1`; proxies tiles/search/geocode/
      autocomplete/indexes/routing/raster to internal services.
- [x] API keys `mrk_<env>_<secret>`, sha256-only storage, shown once,
      expiry + revocation, `last_used_at`.
- [x] Scopes per family; admin token for key management + usage.
- [x] Postgres fixed-window rate limits, 429 + Retry-After.
- [x] Usage events + operator summary endpoint.
- [x] Gateway-owned data catalogue (datasets/releases/artifacts/raster)
      reading only published state; sanitized error model; request-id.
- [x] CORS allowlist (no implicit `*`).
- [x] Python SDK client (`meridian.gateway.client.MeridianClient`).
- [x] Tests: 7 gateway DB tests green on meridian_test; live smoke
      against all four upstreams.
- [ ] JS/TS SDK — not started (limitation).
- [ ] Deployment manifest (container/compose profile) — not started.
- [ ] Load benchmark of gateway hop — not run.
- [ ] Adversarial review of gateway — pending (see WORKLOG).
