"""Durable workflow engine (M3/GEO-0005, ADR-0007).

Postgres-backed durable queue: at-least-once delivery, idempotent
effects, worker leases + heartbeats, bounded retries with backoff,
dead-letter stages, full attempt audit. No exactly-once claims.
"""
