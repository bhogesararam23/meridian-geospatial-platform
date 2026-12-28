"""entity_create apply is pipelined without weakening its failure contract."""
from __future__ import annotations

import sys
import unittest
from contextlib import nullcontext
from pathlib import Path

from psycopg import sql

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.canonical.proposals import ProposalService  # noqa: E402
from tests.db_util import fresh_conn, requires_pg, truncate_canonical  # noqa: E402

GEOMETRY = {
    "payload": {"type": "Point", "coordinates": [100.5, 13.75]},
    "payload_format": "geojson", "source_crs": "OGC:CRS84",
    "axis_order": "lon_lat",
}


class ApplyPipelineScopeTest(unittest.TestCase):
    def test_types_that_read_results_are_not_pipelined(self):
        ps = ProposalService(object())  # no pipeline(): would raise if used
        for ptype in ("entity_retire", "assertion_supersede", "geometry_add",
                      "merge_accept", "split_record", "external_id_map"):
            self.assertIsInstance(ps._apply_pipeline(ptype), nullcontext)


@requires_pg
class ApplyPipelineDbTest(unittest.TestCase):
    def setUp(self):
        self.conn = fresh_conn()
        truncate_canonical(self.conn)
        self.ps = ProposalService(self.conn, actor="test/pipeline")

    def tearDown(self):
        self.conn.rollback()
        self.conn.close()

    def _submit(self, key: str) -> str:
        pid = self.ps.submit(
            "entity_create",
            {"entity_class": "place", "attributes": {"name": key},
             "geometry": GEOMETRY,
             "external_ids": [{"namespace": "t", "external_id": key}]},
            ["open"], agent_id="agent-a", idempotency_key=key)["proposal_id"]
        self.ps.record_verdict(pid, "verifier-1", "1.0", "pass")
        return pid

    def _count(self, table: str) -> int:
        return self.conn.execute(
            sql.SQL("SELECT count(*) FROM {}").format(
                sql.Identifier(table))).fetchone()[0]

    def test_geometry_version_id_matches_stored_row(self):
        decided = self.ps.decide(self._submit("pipeline-ok-1"))
        self.assertEqual(decided["proposal_status"], "accepted")
        stored = self.conn.execute(
            "SELECT geometry_version_id::text FROM geometry_versions").fetchall()
        event = self.conn.execute(
            "SELECT after_ref->>'geometry_version_id' FROM change_events"
            " WHERE event_type='geometry_added'").fetchall()
        self.assertEqual(len(stored), 1)
        self.assertEqual(stored, event)

    def test_late_database_error_rolls_back_and_records_failed(self):
        bad, good = self._submit("pipeline-bad-1"), self._submit("pipeline-good-1")
        self.conn.commit()
        original = self.ps.svc.map_external_id

        def broken(*args, **kwargs):
            # queued in the pipeline: the server reports it only at sync
            self.conn.execute("SELECT 1/0")
            return original(*args, **kwargs)

        self.ps.svc.map_external_id = broken
        decided = self.ps.decide(bad)
        self.assertEqual(decided["proposal_status"], "failed")
        self.assertIn("division by zero", decided["reasons"][0])
        for table in ("entities", "assertions", "geometry_versions",
                      "external_identifier_mappings"):
            self.assertEqual(self._count(table), 0, table)
        self.assertEqual(self.ps.get_proposal(bad)["status"], "failed")

        # the same connection still decides the next proposal
        self.ps.svc.map_external_id = original
        self.assertEqual(self.ps.decide(good)["proposal_status"], "accepted")
        self.assertEqual(self._count("entities"), 1)


if __name__ == "__main__":
    unittest.main()
