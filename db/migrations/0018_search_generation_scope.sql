-- GEO-0011 / M9-G — regional search generations.
--
-- A generation now has a SCOPE: 'global' (default; every entity in the
-- release) or a named region limited to scope_countries. At most one
-- ACTIVE generation per scope (was: one globally), so regions can be
-- built, activated and rolled back independently. Activation also
-- refuses overlapping country coverage between active generations
-- (enforced in activate_generation), so federated queries never return
-- the same place twice.
ALTER TABLE search_index_generations
    ADD COLUMN scope text NOT NULL DEFAULT 'global',
    ADD COLUMN scope_countries text[];

ALTER TABLE search_index_generations
    ADD CONSTRAINT search_gen_scope_countries_chk
    CHECK ((scope = 'global') = (scope_countries IS NULL));

DROP INDEX search_gen_one_active;
CREATE UNIQUE INDEX search_gen_one_active_per_scope
    ON search_index_generations (scope) WHERE status = 'active';
