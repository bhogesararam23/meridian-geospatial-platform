"""The verify stage never reports verdicts the database did not keep."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from psycopg import sql

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.canonical.proposals import ProposalService  # noqa: E402
from meridian.pipeline import stages  # noqa: E402
from meridian.workflow.errors import RetryableError  # noqa: E402
from tests.db_util import fresh_conn, requires_pg, truncate_canonical  # noqa: E402

WORKFLOW = "verify-stage-test"
AGENT = f"pipeline/{WORKFLOW}"


@requires_pg
class VerifyStageTest(unittest.TestCase):
    def setUp(self):
        self.conn = fresh_conn()
        truncate_canonical(self.conn)
        self.ps = ProposalService(self.conn, actor="test/verify")
        self.ctx = SimpleNamespace(
            conn=self.conn, workflow_id=WORKFLOW,
            engine=SimpleNamespace(conn=self.conn))

    def tearDown(self):
        self.conn.rollback()
        self.conn.execute("DROP TRIGGER IF EXISTS verify_test_refuse"
                          " ON proposal_verdicts")
        self.conn.execute("DROP FUNCTION IF EXISTS verify_test_refuse()")
        self.conn.commit()
        self.conn.close()

    def _submit(self, n: int, domains: list[str] | None = None) -> str:
        return self.ps.submit(
            "entity_create",
            {"entity_class": "place", "attributes": {"name": f"p{n}"}},
            domains or ["open"], agent_id=AGENT,
            idempotency_key=f"verify-stage-{n:04d}")["proposal_id"]

    def _verdicts(self) -> list[tuple[str, int]]:
        return self.conn.execute(
            "SELECT verdict, count(*) FROM proposal_verdicts"
            " GROUP BY verdict ORDER BY verdict").fetchall()

    def test_database_refusal_fails_the_stage(self):
        last = [self._submit(n) for n in range(3)][-1]
        self.conn.execute(
            "CREATE FUNCTION verify_test_refuse() RETURNS trigger"
            " LANGUAGE plpgsql AS $$ BEGIN"
            " IF NEW.proposal_id::text = TG_ARGV[0] THEN"
            " RAISE EXCEPTION 'refused by test'; END IF;"
            " RETURN NEW; END $$")
        self.conn.execute(sql.SQL(
            "CREATE TRIGGER verify_test_refuse BEFORE INSERT ON"
            " proposal_verdicts FOR EACH ROW EXECUTE FUNCTION"
            " verify_test_refuse({})").format(sql.Literal(last)))
        self.conn.commit()
        with self.assertRaises(RetryableError):
            stages.verify_proposals(self.ctx)

    def test_counts_match_stored_verdicts_across_batches(self):
        for n in range(5):
            self._submit(n)
        self.conn.commit()
        with patch.object(stages, "VERDICT_BATCH", 2):
            out = stages.verify_proposals(self.ctx)
        self.assertEqual((out["verdicts_pass"], out["verdicts_fail"]), (5, 0))
        self.assertEqual(self._verdicts(), [("pass", 5)])

    def test_replay_keeps_the_first_verdict(self):
        pid = self._submit(1)
        self.ps.record_verdict(
            pid, stages.VERIFIER_ID, stages.VERIFIER_VERSION, "fail")
        self._submit(2)
        self.conn.commit()
        out = stages.verify_proposals(self.ctx)
        self.assertEqual(out["verdicts_replayed"], 1)
        self.assertEqual(self._verdicts(), [("fail", 1), ("pass", 1)])
        decided = stages.decide_proposals(self.ctx)
        self.assertEqual((decided["accepted"], decided["rejected"]), (1, 1))


if __name__ == "__main__":
    unittest.main()
