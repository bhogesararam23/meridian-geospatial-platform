-- GEO-0010 follow-up (#14): publishable browser keys.
-- Additive: empty allowed_origins means "no origin binding" (operator keys).
-- daily_quota NULL means unlimited (operator keys).

ALTER TABLE api_keys
    ADD COLUMN IF NOT EXISTS allowed_origins text[] NOT NULL DEFAULT '{}',
    ADD COLUMN IF NOT EXISTS daily_quota integer
        CHECK (daily_quota IS NULL OR daily_quota > 0);
