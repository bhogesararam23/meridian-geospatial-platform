-- GEO-0011 / M9-J — snapshot-anchored source freshness.
--
-- source_checks fingerprints a dataset's landing URL, which for many
-- sources (GeoNames: a directory listing) carries no version headers, so
-- it can never report "changed". snapshot_checks compares each ARCHIVED
-- snapshot's own source URL against what we actually acquired (size and
-- acquisition time), so "upstream has moved past our snapshot" is a
-- precise, evidence-backed fact that can drive a refresh.
CREATE TABLE snapshot_checks (
    check_id               bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    dataset_id             text NOT NULL REFERENCES datasets(dataset_id),
    snapshot_sha256        text NOT NULL,
    url                    text NOT NULL,
    checked_at             timestamptz NOT NULL DEFAULT clock_timestamp(),
    status                 text NOT NULL
                           CHECK (status IN ('current','changed',
                                             'unavailable')),
    reasons                text[] NOT NULL DEFAULT '{}',
    snapshot_size_bytes    bigint,
    snapshot_acquired_at   timestamptz,
    upstream_size_bytes    bigint,
    upstream_last_modified text,
    upstream_etag          text,
    http_status            int,
    detail                 text
);
CREATE INDEX snapshot_checks_idx
    ON snapshot_checks (dataset_id, url, checked_at DESC);
