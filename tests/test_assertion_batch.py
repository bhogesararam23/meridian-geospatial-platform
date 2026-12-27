"""Accepted entity_create writes attribute assertions in one batch."""
from __future__ import annotations

import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.canonical.proposals import ProposalService  # noqa: E402
from meridian.canonical.service import CanonicalService, DomainError  # noqa: E402
from tests.db_util import fresh_conn, requires_pg, truncate_canonical  # noqa: E402


class _Cursor:
    def __init__(self, conn):
        self.conn = conn

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def executemany(self, sql, seq):
        rows = list(seq)
        self.conn.batches.append((sql, len(rows)))
        self.conn.batch_inserts += len(rows)


class _StubConn:
    def __init__(self):
        self.batches = []
        self.batch_inserts = 0
        self.single_inserts = 0

    def execute(self, sql, params=None):
        text = " ".join(sql.split())
        if "INSERT INTO assertions" in text:
            self.single_inserts += 1
        return self

    def cursor(self):
        return _Cursor(self)


class AssertionBatchOfflineTest(unittest.TestCase):
    def test_record_assertions_uses_one_executemany(self):
        conn = _StubConn()
        svc = CanonicalService(conn, actor="test/assert-batch")
        ids = svc.record_assertions([
            {"subject_type": "entity", "subject_id": "e1",
             "predicate": f"p{i}", "value": i}
            for i in range(10)
        ])
        self.assertEqual(len(ids), 10)
        self.assertEqual(conn.single_inserts, 0)
        self.assertEqual(conn.batch_inserts, 10)
        self.assertEqual(len(conn.batches), 1)

    def test_record_assertion_still_validates_window(self):
        conn = _StubConn()
        svc = CanonicalService(conn, actor="test/assert-batch")
        with self.assertRaises(DomainError):
            svc.record_assertion(
                "entity", "e1", "name", value="x",
                valid_from=date(2021, 1, 2), valid_to=date(2021, 1, 1))
        self.assertEqual(conn.single_inserts, 0)
        mapped = CanonicalService._assertion_row((
            "aid", "entity", "e1", "name", None, None, "x",
            None, None, None, None, None, None, None, "current",
            "process", None, None, ["open"], "test"))
        self.assertEqual(mapped["predicate"], "name")
        self.assertEqual(mapped["value"], "x")


@requires_pg
class AssertionBatchDbTest(unittest.TestCase):
    def setUp(self):
        self.conn = fresh_conn()
        truncate_canonical(self.conn)
        self.ps = ProposalService(self.conn, actor="test/assert-batch")

    def tearDown(self):
        self.conn.rollback()
        self.conn.close()

    def test_entity_create_writes_all_attributes_and_provenance(self):
        attrs = {
            "name": "Kyiv",
            "ascii_name": "Kyiv",
            "country_code": "UA",
            "feature_class": "P",
            "feature_code": "PPLC",
            "population": 1,
            "admin1_code": "12",
            "timezone": "Europe/Kyiv",
            "modification_date": "2026-12-27",
            "alt_names": ["Kiev"],
        }
        submitted = self.ps.submit(
            "entity_create",
            {"entity_class": "place", "attributes": attrs},
            ["open"], agent_id="agent-a",
            idempotency_key="assert-batch-01")
        self.ps.record_verdict(
            submitted["proposal_id"], "verifier-1", "1.0", "pass")
        decided = self.ps.decide(submitted["proposal_id"])
        self.assertEqual(decided["decision"], "accept")
        eid = self.conn.execute(
            "SELECT affected_ids FROM change_events WHERE proposal_id=%s"
            " AND event_type='entity_created'",
            (submitted["proposal_id"],)).fetchone()[0][0]
        n_assert = self.conn.execute(
            "SELECT count(*) FROM assertions WHERE subject_id=%s"
            " AND status='current'", (str(eid),)).fetchone()[0]
        n_prov = self.conn.execute(
            "SELECT count(*) FROM provenance_links WHERE from_type='proposal'"
            " AND from_id=%s AND to_type='assertion'"
            " AND relation='accepted_via'",
            (submitted["proposal_id"],)).fetchone()[0]
        self.assertEqual(n_assert, len(attrs))
        self.assertEqual(n_prov, len(attrs))


if __name__ == "__main__":
    unittest.main()
