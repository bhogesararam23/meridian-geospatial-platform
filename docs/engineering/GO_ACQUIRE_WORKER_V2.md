# Go acquire — persistent worker evolution (PROPOSED)

**Status:** PARTIAL — `worker` keep-alive landed in **0.1.11**;
**metrics/stats** in **0.1.12**; **idempotency_key** process cache in
**0.1.13**; optional durable **`--idempo-file`** in **0.1.14**.
Remaining items below stay PROPOSED.

## CURRENT

- Single-shot stdin JSON tickets: publish, verify, has, purge_tmp, list,
  inventory, HTTPS GET with SSRF pins, Range resume, head_url.
- **Worker mode** (`meridian-acquire worker -c N`): NDJSON tickets in,
  NDJSON results out; concurrency default 4 (max 64).
- Control lines: `quit`/`exit`, `metrics`/`stats` (accepted,
  completed_ok/err, in_flight); final drained metrics on exit.
- Optional `idempotency_key` on tickets: in-process Result cache for
  the worker lifetime (`idempotent_replay` on hits).
- Optional `--idempo-file PATH` / `MERIDIAN_ACQUIRE_IDEMPO_FILE`: JSON
  map persisted across worker restarts (single-process; not distributed).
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
