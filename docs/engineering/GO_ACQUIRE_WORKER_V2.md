# Go acquire — persistent worker evolution (PROPOSED)

**Status:** PROPOSED. Current `meridian-acquire` **0.1.10** remains a
request/response ticket CLI. Do not rebuild existing ops.

## CURRENT

- Single-shot stdin JSON tickets: publish, verify, has, purge_tmp, list,
  inventory, HTTPS GET with SSRF pins, Range resume, head_url.
- Python policy / registry authorization remains authoritative.
- Opt-in via `MERIDIAN_ACQUIRE_USE_GO`.

## TARGET (evidence-gated)

Bounded persistent worker process:

1. Long-lived process; ticket stream on stdin or local unix/TCP socket.
2. Bounded concurrency (worker pool size env-configurable).
3. Per-source rate limit tokens (config from Python policy dump).
4. Graceful shutdown (drain in-flight; refuse new tickets).
5. Structured JSON logs; optional Prometheus text on localhost.
6. Lease / idempotency keys for resume across restarts.
7. Never bypass OSM evaluation_only or dataset cards.

## Non-goals until measured

- Kafka / NATS / gRPC fan-out.
- Kubernetes autoscaling stories.
- Replacing Python policy engine.

## Next implementation slice (when started)

- `meridian-acquire worker --concurrency N` keep-alive mode.
- Integration test: N tickets with shared archive root; assert ledger
  integrity and no duplicate CAS puts.
- Benchmark: tickets/s vs process-per-ticket baseline.

Rollback: unset worker mode; keep 0.1.10 ticket CLI.
