"""Proposal/pipeline negative + policy tests (DB-backed)."""
import unittest

import psycopg.errors

from tests.db_util import requires_pg, fresh_conn, truncate_canonical
from meridian.canonical.service import CanonicalService, DomainError
from meridian.canonical.proposals import ProposalService
from meridian.canonical import ids


def _entity(ps, svc, key, domains=("open",)):
    r = ps.submit("entity_create",
                  {"entity_class": "city", "attributes": {"name": "test"}},
                  list(domains), agent_id="agent-a", idempotency_key=f"key-{key}-0000")
    ps.record_verdict(r["proposal_id"], "verifier-1", "1.0", "pass")
    assert ps.decide(r["proposal_id"])["decision"] == "accept"
    row = ps.conn.execute(
        "SELECT affected_ids FROM change_events WHERE proposal_id=%s"
        " AND event_type='entity_created'", (r["proposal_id"],)).fetchone()
    return row[0][0]


@requires_pg
class TestProposalPipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.conn = fresh_conn()

    @classmethod
    def tearDownClass(cls):
        cls.conn.rollback()
        cls.conn.close()

    def setUp(self):
        truncate_canonical(self.conn)
        self.svc = CanonicalService(self.conn, actor="test")
        self.ps = ProposalService(self.conn, actor="test")

    def tearDown(self):
        self.conn.rollback()

    def test_submit_idempotent_same_key(self):
        r1 = self.ps.submit("entity_create", {"entity_class": "city", "attributes": {"name": "c"}},
                            ["open"], agent_id="a", idempotency_key="idem-0001")
        r2 = self.ps.submit("entity_create", {"entity_class": "city", "attributes": {"name": "c"}},
                            ["open"], agent_id="a", idempotency_key="idem-0001")
        self.assertEqual(r1["proposal_id"], r2["proposal_id"])
        self.assertTrue(r2["idempotent_replay"])
        n = self.conn.execute("SELECT count(*) FROM proposals").fetchone()[0]
        self.assertEqual(n, 1)

    def test_no_verdict_quarantines(self):
        r = self.ps.submit("entity_create", {"entity_class": "city", "attributes": {"name": "c"}},
                           ["open"], agent_id="a", idempotency_key="noverd-01")
        d = self.ps.decide(r["proposal_id"])
        self.assertEqual(d["decision"], "quarantine")
        self.assertEqual(d["proposal_status"], "quarantined")

    def test_agent_self_verdict_not_accepted(self):
        r = self.ps.submit("entity_create", {"entity_class": "city", "attributes": {"name": "c"}},
                           ["open"], agent_id="a", idempotency_key="selfv-001")
        self.ps.record_verdict(r["proposal_id"], "a", "1.0", "pass")  # same agent!
        d = self.ps.decide(r["proposal_id"])
        self.assertEqual(d["decision"], "quarantine")

    def test_fail_verdict_rejects(self):
        r = self.ps.submit("entity_create", {"entity_class": "city", "attributes": {"name": "c"}},
                           ["open"], agent_id="a", idempotency_key="failv-001")
        self.ps.record_verdict(r["proposal_id"], "v-other", "1.0", "fail",
                               findings=["bad evidence"])
        d = self.ps.decide(r["proposal_id"])
        self.assertEqual(d["decision"], "reject")

    def test_verdict_immutable(self):
        r = self.ps.submit("entity_create", {"entity_class": "city", "attributes": {"name": "c"}},
                           ["open"], agent_id="a", idempotency_key="immut-001")
        self.ps.record_verdict(r["proposal_id"], "v1", "1.0", "pass")
        with self.assertRaises(DomainError):
            self.ps.record_verdict(r["proposal_id"], "v1", "1.0", "fail")

    def test_empty_licence_domains_rejected(self):
        r = self.ps.submit("entity_create", {"entity_class": "city", "attributes": {"name": "c"}},
                           [], agent_id="a", idempotency_key="lic-00001")
        self.ps.record_verdict(r["proposal_id"], "v", "1", "pass")
        d = self.ps.decide(r["proposal_id"])
        self.assertEqual(d["decision"], "reject")

    def test_unknown_licence_domain_rejected(self):
        r = self.ps.submit("entity_create", {"entity_class": "city", "attributes": {"name": "c"}},
                           ["bogus-domain"], agent_id="a", idempotency_key="lic-00002")
        self.ps.record_verdict(r["proposal_id"], "v", "1", "pass")
        d = self.ps.decide(r["proposal_id"])
        self.assertEqual(d["decision"], "reject")

    def test_bad_temporal_payload_rejected(self):
        r = self.ps.submit("representation_add",
                           {"entity_id": str(ids.uuid7()), "attributes": {},
                            "valid_from": "2021-01-01", "valid_to": "2020-01-01"},
                           ["open"], agent_id="a", idempotency_key="temp-0001")
        self.ps.record_verdict(r["proposal_id"], "v", "1", "pass")
        d = self.ps.decide(r["proposal_id"])
        self.assertEqual(d["decision"], "reject")

    def test_missing_reference_rejected(self):
        r = self.ps.submit("entity_retire",
                           {"entity_id": str(ids.uuid7()), "reason": "ghost"},
                           ["open"], agent_id="a", idempotency_key="ref-00001")
        self.ps.record_verdict(r["proposal_id"], "v", "1", "pass")
        d = self.ps.decide(r["proposal_id"])
        self.assertEqual(d["decision"], "reject")

    def test_decide_is_idempotent(self):
        r = self.ps.submit("entity_create", {"entity_class": "town", "attributes": {"name": "t"}},
                           ["open"], agent_id="a", idempotency_key="idem-dec01")
        self.ps.record_verdict(r["proposal_id"], "v", "1", "pass")
        d1 = self.ps.decide(r["proposal_id"])
        d2 = self.ps.decide(r["proposal_id"])
        self.assertEqual(d1["decision"], d2["decision"])
        self.assertTrue(d2.get("idempotent_replay"))
        n = self.conn.execute(
            "SELECT count(*) FROM entities WHERE entity_class='town'").fetchone()[0]
        self.assertEqual(n, 1)  # applied exactly once

    def test_schema_invalid_proposal_rejected_at_submit(self):
        with self.assertRaises(DomainError):
            self.ps.submit("not_a_type", {}, ["open"], agent_id="a",
                           idempotency_key="badtype-1")

    def test_quarantined_proposal_recovers_with_verdict(self):
        r = self.ps.submit("entity_create", {"entity_class": "village", "attributes": {"name": "v"}},
                           ["open"], agent_id="a", idempotency_key="quar-0001")
        self.assertEqual(self.ps.decide(r["proposal_id"])["decision"], "quarantine")
        self.ps.record_verdict(r["proposal_id"], "v", "1", "pass")
        d = self.ps.decide(r["proposal_id"])
        self.assertEqual(d["decision"], "accept")

    def test_change_events_recorded(self):
        eid = _entity(self.ps, self.svc, "ce1")
        hist = self.svc.change_history(eid)
        self.assertTrue(any(h["event_type"] == "entity_created" for h in hist))
        # change events immutable at DB level
        with self.assertRaises(psycopg.errors.RaiseException):
            self.conn.execute(
                "UPDATE change_events SET actor='hax' WHERE change_event_id=%s",
                (hist[0]["change_event_id"],))
            self.conn.commit()

    def test_observations_immutable(self):
        oid = self.svc.record_observation("a", "m", "1")
        with self.assertRaises(psycopg.errors.RaiseException):
            self.conn.execute("UPDATE observations SET observer='x' WHERE observation_id=%s",
                              (oid,))
            self.conn.commit()


if __name__ == "__main__":
    unittest.main()
