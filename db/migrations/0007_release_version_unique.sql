-- GEO-0005 adversarial-review remediation (review 3: licensing/publication).
--
-- releases.version was computed as max(version)+1 with no uniqueness, so
-- two concurrent builds could mint the same version and corrupt ordering.
-- Release keys were already UNIQUE; make version unique too so the race
-- fails loudly instead of silently duplicating.

ALTER TABLE releases
    ADD CONSTRAINT releases_version_key UNIQUE (version);
