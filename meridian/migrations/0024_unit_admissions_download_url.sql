-- #57 — persist the publisher-declared download URL per admitted unit
-- so acquisition binds to that exact URL, not a path substring.
ALTER TABLE unit_admissions ADD COLUMN download_url text;