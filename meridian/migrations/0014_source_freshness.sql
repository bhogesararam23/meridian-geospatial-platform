-- GEO-0011 / M9 §12 — source freshness tracking.
-- One row per monitor check; derived state is computed at read time
-- (latest check per dataset vs cadence), never stored stale.

CREATE TABLE source_checks (
    check_id       bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    dataset_id     text NOT NULL REFERENCES datasets(dataset_id),
    checked_at     timestamptz NOT NULL DEFAULT now(),
    -- current: upstream unchanged vs previous successful check
    -- changed: etag/last-modified/length differs from previous success
    -- unavailable: network or HTTP error reaching the source
    -- not_monitorable: dataset has no directly-fetchable URL
    status         text NOT NULL
                  CHECK (status IN ('current','changed','unavailable',
                                    'not_monitorable')),
    url            text,
    http_status    int,
    etag           text,
    last_modified  text,  -- raw HTTP Last-Modified header (opaque string)
    content_length bigint,
    detail         text
);

CREATE INDEX source_checks_dataset_time
    ON source_checks (dataset_id, checked_at DESC);
