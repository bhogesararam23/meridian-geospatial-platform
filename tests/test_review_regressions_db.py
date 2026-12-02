"""Regression tests for GEO-0004 adversarial-review findings (DB-backed)."""
import unittest

from tests.db_util import requires_pg, fresh_conn, truncate_canonical
from meridian.canonical.service import CanonicalService, DomainError, Conflict
from meridian.canonical.proposals import ProposalService
from meridian.canonical import ids
from meridian.extract.runner import run_extraction


def _accept(ps, pid):
    ps.record_verdict(pid, "independent-v", "1.0", "pass")
    return ps.decide(pid)


def _entity(ps, domains=("open",), attrs=None, cls="city", key=None):
    r = ps.submit("entity_create",
                  {"entity_class": cls,
                   "attributes": attrs if attrs is not None else {"name": "n"}},
                  list(domains), agent_id="agent-a",
                  idempotency_key=key or f"rev-{ids.uuid7().hex[:12]}")
    d = _accept(ps, r["proposal_id"])
    assert d["decision"] == "accept", d
    row = ps.conn.execute(
        "SELECT affected_ids->>0 FROM change_events WHERE proposal_id=%s"
        " AND event_type='entity_created'", (r["proposal_id"],)).fetchone()
    return row[0]


@requires_pg
class TestReviewRegressions(unittest.TestCase):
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

    # ---- licence-domain laundering ----

    def test_merge_unions_predecessor_domains(self):
        e_osm = _entity(self.ps, domains=("osm",))
        e_open = _entity(self.ps, domains=("open",))
        m = self.ps.submit(
            "merge_accept",
            {"entity_ids": [e_osm, e_open], "survivor_id": e_open,
             "reason": "dup"},
            ["open"], agent_id="a", idempotency_key="rev-mrg-01")
        d = _accept(self.ps, m["proposal_id"])
        self.assertEqual(d["decision"], "accept", d)
        ent = self.svc.get_entity(e_open)
        self.assertIn("osm", ent["licence_domains"])
        self.assertIn("open", ent["licence_domains"])

    def test_disjoint_domain_claim_quarantined(self):
        # entity carries osm lineage; a proposal declaring only 'open'
        # evidence for it must not silently accept
        e = _entity(self.ps, domains=("osm",))
        r = self.ps.submit(
            "assertion_add",
            {"subject_type": "entity", "subject_id": e,
             "predicate": "name", "value": "laundered"},
            ["open"], agent_id="a", idempotency_key="rev-launder")
        self.ps.record_verdict(r["proposal_id"], "v", "1", "pass")
        d = self.ps.decide(r["proposal_id"])
        self.assertEqual(d["decision"], "quarantine")
        self.assertTrue(any("domain" in x for x in d["reasons"]))

    def test_overclaimed_domain_quarantined(self):
        # osm-derived entity; proposal additionally claims 'open' — a
        # domain no evidence supports. Under-claiming unions at apply,
        # but over-claiming is laundering (GEO-0005 review 3).
        e = _entity(self.ps, domains=("osm",))
        r = self.ps.submit(
            "assertion_add",
            {"subject_type": "entity", "subject_id": e,
             "predicate": "name", "value": "laundered"},
            ["osm", "open"], agent_id="a", idempotency_key="rev-overclaim")
        self.ps.record_verdict(r["proposal_id"], "v", "1", "pass")
        d = self.ps.decide(r["proposal_id"])
        self.assertIn(d["decision"], ("quarantine", "reject"), d)
        self.assertTrue(any("domain" in x for x in d["reasons"]))

    def test_assertion_add_unions_subject_domains(self):
        e = _entity(self.ps, domains=("osm",))
        r = self.ps.submit(
            "assertion_add",
            {"subject_type": "entity", "subject_id": e,
             "predicate": "name", "value": "kept"},
            ["osm"], agent_id="a", idempotency_key="rev-domunion")
        d = _accept(self.ps, r["proposal_id"])
        self.assertEqual(d["decision"], "accept", d)
        aid = self.conn.execute(
            "SELECT affected_ids->>0 FROM change_events"
            " WHERE proposal_id=%s", (r["proposal_id"],)).fetchone()
        # find the assertion via origin_id
        row = self.conn.execute(
            "SELECT licence_domains FROM assertions WHERE origin_id=%s",
            (r["proposal_id"],)).fetchone()
        self.assertIn("osm", row[0])

    # ---- representation_assertion_links PK fix ----

    def test_representation_add_with_assertion_links(self):
        e = _entity(self.ps)
        r = self.ps.submit(
            "assertion_add",
            {"subject_type": "entity", "subject_id": e,
             "predicate": "name", "value": "x"},
            ["open"], agent_id="a", idempotency_key="rev-assert-1")
        _accept(self.ps, r["proposal_id"])
        aid = self.conn.execute(
            "SELECT assertion_id FROM assertions WHERE origin_id=%s",
            (r["proposal_id"],)).fetchone()[0]
        rep = self.ps.submit(
            "representation_add",
            {"entity_id": e, "attributes": {"name": "x"},
             "assertion_ids": [str(aid)]},
            ["open"], agent_id="a", idempotency_key="rev-rep-001")
        d = _accept(self.ps, rep["proposal_id"])
        self.assertEqual(d["decision"], "accept", d)
        n = self.conn.execute(
            "SELECT count(*) FROM representation_assertion_links").fetchone()[0]
        self.assertEqual(n, 1)

    # ---- merge visibility + split guards ----

    def test_merged_entity_assertions_visible_on_survivor(self):
        e1 = _entity(self.ps, attrs={"name": "old"})
        e2 = _entity(self.ps)
        self.svc.record_assertion("entity", e1, "legacy_name",
                                   value="historic", licence_domains=["open"])
        m = self.ps.submit(
            "merge_accept",
            {"entity_ids": [e1, e2], "survivor_id": e2, "reason": "dup"},
            ["open"], agent_id="a", idempotency_key="rev-mrg-vis")
        _accept(self.ps, m["proposal_id"])
        names = {a["predicate"] for a in self.svc.assertions_for("entity", e2)}
        self.assertIn("legacy_name", names)

    def test_split_requires_two_parts(self):
        e = _entity(self.ps)
        r = self.ps.submit(
            "split_record",
            {"entity_id": e, "parts": [{"entity_class": "place"}]},
            ["open"], agent_id="a", idempotency_key="rev-split1")
        self.ps.record_verdict(r["proposal_id"], "v", "1", "pass")
        d = self.ps.decide(r["proposal_id"])
        self.assertEqual(d["decision"], "reject")

    # ---- apply failure -> 'failed' status ----

    def test_apply_failure_records_failed_status(self):
        e = _entity(self.ps)
        r = self.ps.submit(
            "representation_add",
            {"entity_id": e, "attributes": {"k": "v"}},
            ["open"], agent_id="a", idempotency_key="rev-fail-001")
        self.ps.record_verdict(r["proposal_id"], "v", "1", "pass")
        orig = self.ps._apply
        def boom(conn, prop):
            raise RuntimeError("simulated apply crash")
        self.ps._apply = boom
        try:
            d = self.ps.decide(r["proposal_id"])
        finally:
            self.ps._apply = orig
        self.assertEqual(d["decision"], "failed")
        self.assertEqual(d["proposal_status"], "failed")
        # failed is re-decidable: fixing the fault allows acceptance
        d2 = self.ps.decide(r["proposal_id"])
        self.assertEqual(d2["decision"], "accept", d2)

    # ---- idempotency key payload conflict ----

    def test_idempotency_key_payload_conflict(self):
        p1 = {"entity_class": "city", "attributes": {"name": "a"}}
        self.ps.submit("entity_create", p1, ["open"], agent_id="a",
                       idempotency_key="rev-idem-001")
        with self.assertRaises(Conflict):
            self.ps.submit("entity_create",
                           {"entity_class": "city",
                            "attributes": {"name": "DIFFERENT"}},
                           ["open"], agent_id="a",
                           idempotency_key="rev-idem-001")

    # ---- zero-evidence entity_create ----

    def test_entity_create_requires_evidence(self):
        r = self.ps.submit("entity_create", {"entity_class": "city"},
                           ["open"], agent_id="a",
                           idempotency_key="rev-noev-001")
        self.ps.record_verdict(r["proposal_id"], "v", "1", "pass")
        d = self.ps.decide(r["proposal_id"])
        self.assertEqual(d["decision"], "reject")

    # ---- snapshot checksum verification ----

    def test_snapshot_sha256_mismatch_rejected(self):
        with self.assertRaises(ValueError):
            run_extraction(self.conn, b"{}", dataset_id="ds",
                           licence_domain="open",
                           snapshot_sha256="0" * 64, actor="t")

    # ---- service-level canonical-write guards ----

    def test_canonical_writes_require_proposal_path(self):
        with self.assertRaises(DomainError):
            self.svc.record_relationship("part_of", ids.uuid7(), ids.uuid7(),
                                         status="accepted")
        with self.assertRaises(DomainError):
            self.svc.map_external_id("osm", "x", entity_id=ids.uuid7(),
                                     status="confirmed")
        with self.assertRaises(DomainError):
            self.svc.record_assertion("entity", ids.uuid7(), "p",
                                      status="superseded")


if __name__ == "__main__":
    unittest.main()
