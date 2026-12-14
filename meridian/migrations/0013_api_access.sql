-- GEO-0010 / M8 — migration 0013: public API access control.
--
-- api_keys: hashed API credentials (raw secret never stored).
-- api_rate_counters: Postgres fixed-window rate-limit counters shared
--   across workers (ADR-0015).
-- api_usage_events: bounded per-request usage accounting.

CREATE TABLE api_keys (
    key_id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    prefix          text NOT NULL,               -- e.g. 'mrk_live_a1b2'
    key_hash        text NOT NULL UNIQUE,        -- sha256 hex of raw key
    label           text,
    scopes          text[] NOT NULL DEFAULT '{}',
    environment     text NOT NULL DEFAULT 'dev'
                    CHECK (environment IN ('dev','staging','live')),
    rate_limit_rpm  integer NOT NULL DEFAULT 600 CHECK (rate_limit_rpm > 0),
    expires_at      timestamptz,
    revoked_at      timestamptz,
    last_used_at    timestamptz,
    created_by      text NOT NULL,
    created_at      timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX api_keys_prefix_idx ON api_keys (prefix);

CREATE TABLE api_rate_counters (
    key_id          uuid NOT NULL REFERENCES api_keys(key_id) ON DELETE CASCADE,
    family          text NOT NULL,
    window_start    timestamptz NOT NULL,
    count           integer NOT NULL DEFAULT 0,
    PRIMARY KEY (key_id, family, window_start)
);
CREATE INDEX api_rate_counters_window_idx
    ON api_rate_counters (window_start);

CREATE TABLE api_usage_events (
    event_id        bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    key_id          uuid REFERENCES api_keys(key_id) ON DELETE SET NULL,
    key_prefix      text,
    family          text NOT NULL,
    method          text NOT NULL,
    path            text NOT NULL,
    status          integer NOT NULL,
    duration_ms     integer NOT NULL,
    ts              timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX api_usage_events_ts_idx ON api_usage_events (ts);
CREATE INDEX api_usage_events_key_idx ON api_usage_events (key_id, ts);
