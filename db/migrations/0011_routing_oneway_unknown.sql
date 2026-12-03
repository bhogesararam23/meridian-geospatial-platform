-- GEO-0009 / M6 closeout — migration 0011: honest oneway vocabulary.
--
-- TIGER/Line carries no direction-of-travel attribute. Storing
-- oneway='no' asserted verified two-way travel — a claim the source
-- cannot support. 'unknown' now means "direction not established by
-- source"; the engine routes both directions under an explicit
-- exploratory assumption disclosed in responses. 'no' remains for
-- sources that positively assert bidirectional travel.

ALTER TABLE routing_edges
    DROP CONSTRAINT IF EXISTS routing_edges_oneway_check;
ALTER TABLE routing_edges
    ADD CONSTRAINT routing_edges_oneway_check
    CHECK (oneway IN ('no','yes','reverse','unknown'));
ALTER TABLE routing_edges
    ALTER COLUMN oneway SET DEFAULT 'unknown';
