# Go acquire — persistent worker evolution (PROPOSED)

**Status:** PARTIAL — `worker` keep-alive landed in **0.1.11**;
**metrics/stats** in **0.1.12**; **idempotency_key** process cache in
**0.1.13**; optional durable **`--idempo-file`** in **0.1.14**;
per-dataset **`--rate-per-sec`** token bucket in **0.1.15**;
policy **`--rate-table`** JSON in **0.1.16** (co-located only).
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
- Optional `--rate-per-sec` / `MERIDIAN_ACQUIRE_RATE_PER_SEC`: uniform
  per-key token bucket; denies with `error=rate_limited`.
- Optional `--rate-table` / `MERIDIAN_ACQUIRE_RATE_TABLE`: JSON
  `{"default":N,"datasets":{id:rate}}` from Python
  `meridian.acquire.rate_policy` (card `access.rate_limit_per_sec` etc.).
  Not a distributed quota.
- Python file leases (`meridian.acquire.leases`) for multi-process
  co-located coordination; bridged from `run_worker_batch`.
- Python policy / registry authorization remains authoritative.
- Opt-in via `MERIDIAN_ACQUIRE_USE_GO`.

## TARGET (evidence-gated)

Bounded persistent worker process:

1. Long-lived process; ticket stream on stdin or local unix/TCP socket.
2. Bounded concurrency (worker pool size env-configurable).
3. ~~Per-source rate limit tokens~~ / ~~policy-driven rates~~ — local
   table landed; distributed counters still open.
4. Graceful shutdown (drain in-flight; refuse new tickets).
5. Structured JSON logs; optional Prometheus text on localhost.
6. ~~Lease / idempotency keys~~ — idempo-file + Python file leases;
   cross-host leases open.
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
