# GEO-0010 — M8 Public API Gateway

**Status:** implemented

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
- [x] Python SDK client (`sdks/python` / `meridian_client.MeridianClient`;
      `meridian.gateway.client` is a deprecated re-export shim — #36).
- [x] TypeScript SDK `sdks/typescript` (`@meridian/sdk`, 15 tests,
      tsc build, examples; not published).
- [x] Tests: 18 gateway tests green on meridian_test (host AND inside
      deployed container); renderer 46/46; browser E2E 17/17.
- [x] Gateway hardening: true streaming, request-body caps, complete
      scope map, admin-gated cache stats, usage-retention CLI,
      constant-time admin compare, CORS ordering fix.
- [x] Web map on gateway only (runtime config.js, restricted browser
      key); Playwright E2E harness `e2e/run.mjs`.
- [x] Deployment: Dockerfile + docker-compose.deploy.yml + nginx
      same-origin proxy; verified live (all healthy, /v1 proxied,
      auth gates exercised).
- [x] Adversarial reviews G1 (updated), G2, G3 — see REVIEWS.md.
- [ ] Formal multi-worker load benchmark (p50/p95/p99) — deferred M9.
- [ ] OpenAPI curated schemas for proxied families — FastAPI serves
      owned routes; proxied families documented in PUBLIC_API.md.
