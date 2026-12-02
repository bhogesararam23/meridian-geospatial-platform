"""DB-backed domain tests: identity lifecycle, bitemporal history,
external IDs, merge/split, provenance. Requires local PostGIS."""
import unittest
from datetime import date, datetime, timedelta, timezone

from tests.db_util import requires_pg, fresh_conn, truncate_canonical
from meridian.canonical.service import CanonicalService, DomainError
from meridian.canonical.proposals import ProposalService
from meridian.canonical import ids
from meridian.canonical.geometry import GeometryInput


def _mk_entity(ps, cls="city", domains=("open",), key=None, attrs=None):
    key = "testkey-" + (key or ids.uuid7().hex)
    r = ps.submit("entity_create",
                  {"entity_class": cls,
                   "attributes": attrs if attrs is not None
                   else {"fixture_marker": "t"}},
                  list(domains), agent_id="test-agent", idempotency_key=key)
    ps.record_verdict(r["proposal_id"], "verifier-x", "1.0", "pass")
    d = ps.decide(r["proposal_id"])
    assert d["decision"] == "accept", d
    eid = conn_entity_id(ps, r["proposal_id"])
    return eid


def conn_entity_id(ps, proposal_id):
    row = ps.conn.execute(
        "SELECT affected_ids FROM change_events WHERE proposal_id=%s"
        " AND event_type='entity_created' LIMIT 1", (proposal_id,)).fetchone()
    return row[0][0] if row else None


@requires_pg
class TestEntityLifecycle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.conn = fresh_conn()

    @classmethod
    def tearDownClass(cls):
        try:
            cls.conn.rollback()
        finally:
            cls.conn.close()

    def setUp(self):
        truncate_canonical(self.conn)
        self.svc = CanonicalService(self.conn, actor="test")
        self.ps = ProposalService(self.conn, actor="test")

    def tearDown(self):
        self.conn.rollback()

    def test_create_entity_via_proposal_only(self):
        eid = _mk_entity(self.ps, "city", attrs={"name": "Berlin"})
        ent = self.svc.get_entity(eid)
        self.assertEqual(ent["entity_class"], "city")
        self.assertEqual(ent["lifecycle_status"], "active")
        self.assertTrue(ent["public_id"].startswith("mer:entity/"))
        self.assertEqual(ent["public_id"], f"mer:entity/{eid}")

    def test_entity_id_is_uuid7_time_ordered(self):
        e1 = _mk_entity(self.ps, key="k1")
        e2 = _mk_entity(self.ps, key="k2")
        self.assertLess(e1, e2)  # uuid7 sorts by creation time
        u = ids.uuid7()
        self.assertEqual(u.version, 7)

    def test_public_id_resolution(self):
        eid = _mk_entity(self.ps)
        ent = self.svc.get_entity_by_public_id(f"mer:entity/{eid}")
        self.assertIsNotNone(ent)
        self.assertEqual(ent["entity_id"], eid)

    def test_retire_entity(self):
        eid = _mk_entity(self.ps)
        r = self.ps.submit("entity_retire", {"entity_id": eid, "reason": "test"},
                           ["open"], agent_id="a", idempotency_key="testkey-ret-1")
        self.ps.record_verdict(r["proposal_id"], "v", "1", "pass")
        self.assertEqual(self.ps.decide(r["proposal_id"])["decision"], "accept")
        self.assertEqual(self.svc.get_entity(eid)["lifecycle_status"], "retired")
        # cannot retire twice
        r2 = self.ps.submit("entity_retire", {"entity_id": eid, "reason": "again"},
                            ["open"], agent_id="a", idempotency_key="testkey-ret-2")
        self.ps.record_verdict(r2["proposal_id"], "v", "1", "pass")
        self.assertEqual(self.ps.decide(r2["proposal_id"])["decision"], "reject")

    def test_merge_preserves_both_identities(self):
        a = _mk_entity(self.ps, key="ma")
        b = _mk_entity(self.ps, key="mb")
        r = self.ps.submit("merge_accept",
                           {"entity_ids": [a, b], "survivor_id": a, "reason": "dup"},
                           ["open"], agent_id="a", idempotency_key="testkey-m-1")
        self.ps.record_verdict(r["proposal_id"], "v", "1", "pass")
        self.assertEqual(self.ps.decide(r["proposal_id"])["decision"], "accept")
        sa, sb = self.svc.get_entity(a), self.svc.get_entity(b)
        self.assertEqual(sa["lifecycle_status"], "active")
        self.assertEqual(sb["lifecycle_status"], "merged")
        self.assertEqual(sb["successor_id"], a)
        # predecessor still resolvable — history preserved
        self.assertIsNotNone(self.svc.get_entity(b))
        hist = self.svc.change_history(b)
        self.assertTrue(any(h["event_type"] == "entity_merged" for h in hist))

    def test_merge_rejects_non_active(self):
        a = _mk_entity(self.ps, key="ma2")
        b = _mk_entity(self.ps, key="mb2")
        # retire b first
        rr = self.ps.submit("entity_retire", {"entity_id": b, "reason": "x"},
                            ["open"], agent_id="a", idempotency_key="testkey-mr")
        self.ps.record_verdict(rr["proposal_id"], "v", "1", "pass")
        self.ps.decide(rr["proposal_id"])
        r = self.ps.submit("merge_accept",
                           {"entity_ids": [a, b], "survivor_id": a, "reason": "dup"},
                           ["open"], agent_id="a", idempotency_key="testkey-m-2")
        self.ps.record_verdict(r["proposal_id"], "v", "1", "pass")
        self.assertEqual(self.ps.decide(r["proposal_id"])["decision"], "reject")

    def test_split_preserves_lineage(self):
        p = _mk_entity(self.ps, key="sp")
        r = self.ps.submit("split_record",
                           {"entity_id": p, "parts": [
                               {"entity_class": "city", "attributes": {"name": "N"}},
                               {"entity_class": "city", "attributes": {"name": "S"}}]},
                           ["open"], agent_id="a", idempotency_key="testkey-s-1")
        self.ps.record_verdict(r["proposal_id"], "v", "1", "pass")
        self.assertEqual(self.ps.decide(r["proposal_id"])["decision"], "accept")
        self.assertEqual(self.svc.get_entity(p)["lifecycle_status"], "split")
        rows = self.conn.execute(
            "SELECT entity_id, predecessor_id FROM entities WHERE predecessor_id=%s",
            (p,)).fetchall()
        self.assertEqual(len(rows), 2)

    def test_cannot_create_entity_with_existing_id(self):
        eid = _mk_entity(self.ps, key="dup1")
        r = self.ps.submit("entity_create",
                           {"entity_id": eid, "entity_class": "city",
                            "attributes": {"name": "dup"}},
                           ["open"], agent_id="a", idempotency_key="testkey-dup2")
        self.ps.record_verdict(r["proposal_id"], "v", "1", "pass")
        self.assertEqual(self.ps.decide(r["proposal_id"])["decision"], "reject")


@requires_pg
class TestBitemporal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.conn = fresh_conn()

    @classmethod
    def tearDownClass(cls):
        try:
            cls.conn.rollback()
        finally:
            cls.conn.close()

    def setUp(self):
        truncate_canonical(self.conn)
        self.svc = CanonicalService(self.conn, actor="test")
        self.ps = ProposalService(self.conn, actor="test")

    def _entity(self, key):
        return _mk_entity(self.ps, key=key)

    def _assert(self, eid, pred, val, vf=None, vt=None, status="current"):
        return self.svc.record_assertion(
            "entity", eid, pred, value=val, valid_from=vf, valid_to=vt,
            licence_domains=["open"], status=status)

    def test_valid_time_filtering(self):
        eid = self._entity("bt1")
        self._assert(eid, "name", "Old", vf=date(2020,1,1), vt=date(2021,1,1))
        self._assert(eid, "name", "New", vf=date(2021,1,1))
        # world date 2020-06 -> Old; 2022 -> New
        r2020 = [a for a in self.svc.assertions_for(
            "entity", eid, as_of_world=date(2020,6,1)) if a["predicate"] == "name"]
        r2022 = [a for a in self.svc.assertions_for(
            "entity", eid, as_of_world=date(2022,1,1)) if a["predicate"] == "name"]
        self.assertEqual([a["value"] for a in r2020], ["Old"])
        self.assertEqual([a["value"] for a in r2022], ["New"])

    def test_transaction_time_as_of(self):
        eid = self._entity("bt2")
        a1 = self._assert(eid, "capital", "yes")
        t1 = self.conn.execute("SELECT recorded_at FROM assertions WHERE assertion_id=%s",
                               (a1,)).fetchone()[0]
        # supersede via proposal
        r = self.ps.submit("assertion_supersede",
                           {"old_assertion_id": a1,
                            "new_assertion": {"predicate": "capital", "value": "no"}},
                           ["open"], agent_id="a", idempotency_key="testkey-sup-1")
        self.ps.record_verdict(r["proposal_id"], "v", "1", "pass")
        self.ps.decide(r["proposal_id"])
        # as-of just after t1 (before supersession commit time) -> old claim
        before = [a for a in self.svc.assertions_for(
            "entity", eid, as_of_tx=t1) if a["predicate"] == "capital"]
        self.assertEqual(len(before), 1)
        self.assertEqual(before[0]["value"], "yes")
        # current -> new claim only
        now = [a for a in self.svc.assertions_for("entity", eid)
               if a["predicate"] == "capital"]
        vals = [a["value"] for a in now]
        self.assertIn("no", vals)
        self.assertNotIn("yes", vals)

    def test_retroactive_correction(self):
        eid = self._entity("bt3")
        a1 = self._assert(eid, "population", 1000, vf=date(2020,1,1))
        # retroactively correct: supersede with valid_from earlier
        r = self.ps.submit("assertion_supersede",
                           {"old_assertion_id": a1,
                            "new_assertion": {"predicate": "population",
                                              "value": 1200,
                                              "valid_from": "2019-01-01"}},
                           ["open"], agent_id="a", idempotency_key="testkey-retro-1")
        self.ps.record_verdict(r["proposal_id"], "v", "1", "pass")
        self.ps.decide(r["proposal_id"])
        # world-date 2019-06 now shows corrected value
        r2019 = [a for a in self.svc.assertions_for(
            "entity", eid, as_of_world=date(2019,6,1))
            if a["predicate"] == "population"]
        self.assertEqual([a["value"] for a in r2019], [1200])
        # but transaction-time before correction still shows nothing for 2019
        old_tx = self.conn.execute(
            "SELECT recorded_at FROM assertions WHERE assertion_id=%s", (a1,)
        ).fetchone()[0]
        # a1 valid_from=2020 so as_of_world=2019-06 at old tx -> empty
        hist = [a for a in self.svc.assertions_for(
            "entity", eid, as_of_world=date(2019,6,1), as_of_tx=old_tx)
            if a["predicate"] == "population"]
        self.assertEqual(hist, [])

    def test_open_ended_interval(self):
        eid = self._entity("bt4")
        self._assert(eid, "status", "active")
        far = [a for a in self.svc.assertions_for(
            "entity", eid, as_of_world=date(2100,1,1))
            if a["predicate"] == "status"]
        self.assertEqual(len(far), 1)

    def test_contradictory_claims_coexist(self):
        eid = self._entity("bt5")
        self._assert(eid, "name", "Alpha", status="current")
        self._assert(eid, "name", "Beta", status="disputed")
        all_ = [a for a in self.svc.assertions_for("entity", eid)
                if a["predicate"] == "name"]
        self.assertEqual(len(all_), 2)  # disagreement preserved, not merged

    def test_invalid_interval_rejected(self):
        eid = self._entity("bt6")
        with self.assertRaises(DomainError):
            self._assert(eid, "x", 1, vf=date(2021,1,1), vt=date(2020,1,1))


@requires_pg
class TestExternalIdsAndProvenance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.conn = fresh_conn()

    @classmethod
    def tearDownClass(cls):
        try:
            cls.conn.rollback()
        finally:
            cls.conn.close()

    def setUp(self):
        truncate_canonical(self.conn)
        self.svc = CanonicalService(self.conn, actor="test")
        self.ps = ProposalService(self.conn, actor="test")

    def test_external_id_roundtrip(self):
        self.svc.upsert_source("geonames", {"provider_id": "geonames"})
        eid = _mk_entity(self.ps, key="ext1")
        r = self.ps.submit("external_id_map",
                           {"namespace": "geonames", "external_id": "2950159",
                            "entity_id": eid, "provider_id": "geonames"},
                           ["open"], agent_id="a", idempotency_key="testkey-ext-1")
        self.ps.record_verdict(r["proposal_id"], "v", "1", "pass")
        self.ps.decide(r["proposal_id"])
        res = self.svc.resolve_external_id("geonames", "2950159")
        self.assertEqual(len(res), 1)
        self.assertEqual(res[0]["entity_id"], eid)
        self.assertEqual(res[0]["status"], "confirmed")

    def test_conflicting_mapping_detected(self):
        a = _mk_entity(self.ps, key="ca")
        b = _mk_entity(self.ps, key="cb")
        r1 = self.ps.submit("external_id_map",
                            {"namespace": "n", "external_id": "X", "entity_id": a},
                            ["open"], agent_id="a", idempotency_key="testkey-cf-1")
        self.ps.record_verdict(r1["proposal_id"], "v", "1", "pass")
        self.ps.decide(r1["proposal_id"])
        # second mapping to different entity -> policy quarantine/reject
        r2 = self.ps.submit("external_id_map",
                            {"namespace": "n", "external_id": "X", "entity_id": b},
                            ["open"], agent_id="a", idempotency_key="testkey-cf-2")
        self.ps.record_verdict(r2["proposal_id"], "v", "1", "pass")
        d = self.ps.decide(r2["proposal_id"])
        self.assertIn(d["decision"], ("quarantine", "reject"))

    def test_provenance_link_walk(self):
        eid = _mk_entity(self.ps, key="pv")
        oid = self.svc.record_observation("agent-x", "manual", "1.0")
        aid = self.svc.record_assertion("entity", eid, "name", value="X",
                                        origin_type="observation", origin_id=oid,
                                        licence_domains=["open"])
        self.svc.link("source_record", str(ids.uuid7()), "assertion", aid, "supports")
        links = self.svc.provenance_for("assertion", aid, direction="in")
        self.assertTrue(any(l["relation"] == "supports" for l in links))

    def test_licence_domain_propagates_to_entity(self):
        eid = _mk_entity(self.ps, domains=("osm",), key="lic1")
        ent = self.svc.get_entity(eid)
        self.assertIn("osm", ent["licence_domains"])


if __name__ == "__main__":
    unittest.main()
