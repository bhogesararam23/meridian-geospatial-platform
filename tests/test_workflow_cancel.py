"""GEO-0011: operator cancel — never silently 'succeeds', no zombies."""
import unittest

from tests.db_util import requires_pg, fresh_conn, truncate_canonical
from meridian.workflow.engine import Engine, StageDef
from meridian.workflow.errors import WorkflowError
from meridian.workflow.worker import Worker


def _ok(ctx):
    return {"stage": ctx.stage}


@requires_pg
class CancelTest(unittest.TestCase):
    def setUp(self):
        self.conn = fresh_conn()
        truncate_canonical(self.conn)
        self.e = Engine(self.conn)
        self.e.register_pipeline("cx", [StageDef("a", _ok),
                                        StageDef("b", _ok),
                                        StageDef("c", _ok)])
        self.w = Worker(self.e, worker_id="w1", lease_ttl=30)

    def tearDown(self):
        self.conn.close()

    def _submit(self, key="k1"):
        r = self.e.submit("cx", {}, key)
        self.conn.commit()
        return r["workflow_id"]

    def _stages(self, wf):
        return {s["stage"]: s["status"]
                for s in self.e.get_workflow(wf)["stages"]}

    def test_cancel_pending_workflow_fails_loudly_and_is_not_claimable(self):
        wf = self._submit()
        res = self.e.cancel(wf, "wrong scope")
        self.assertEqual(res["stages_skipped"], 3)
        got = self.e.get_workflow(wf)
        self.assertEqual(got["status"], "failed")
        self.assertEqual(got["error"], {"cancelled": True,
                                        "reason": "wrong scope"})
        self.assertEqual(set(self._stages(wf).values()), {"skipped"})
        self.assertIsNone(self.w.run_once())          # nothing to run

    def test_completed_stages_keep_their_outputs(self):
        wf = self._submit()
        self.w.run_once()                              # stage a completes
        self.e.cancel(wf, "stop")
        st = self._stages(wf)
        self.assertEqual(st["a"], "completed")
        self.assertEqual(st["b"], "skipped")
        self.assertEqual(self.e.get_workflow(wf)["status"], "failed")

    def test_in_flight_worker_cannot_resurrect_cancelled_workflow(self):
        wf = self._submit()
        claimed = self.e.claim("w1", lease_ttl=30)
        self.assertIsNotNone(claimed)
        self.e.cancel(wf, "operator")
        with self.assertRaises(WorkflowError):
            self.e.complete(claimed.stage_id, "w1", {"late": True})
        self.assertEqual(self.e.get_workflow(wf)["status"], "failed")
        self.assertNotIn("completed", self._stages(wf).values())

    def test_cannot_cancel_finished_workflow(self):
        wf = self._submit()
        while self.w.run_once() is not None:
            pass
        self.assertEqual(self.e.get_workflow(wf)["status"], "completed")
        with self.assertRaises(WorkflowError):
            self.e.cancel(wf, "too late")
        self.assertEqual(self.e.get_workflow(wf)["status"], "completed")

    def test_reason_required_and_unknown_workflow(self):
        wf = self._submit()
        with self.assertRaises(WorkflowError):
            self.e.cancel(wf, "  ")
        with self.assertRaises(WorkflowError):
            self.e.cancel("00000000-0000-0000-0000-000000000000", "x")
        self.assertEqual(self.e.get_workflow(wf)["status"], "pending")

    def test_resubmit_under_new_key_after_cancel(self):
        wf = self._submit("k1")
        self.e.cancel(wf, "redo")
        wf2 = self._submit("k2")
        while self.w.run_once() is not None:
            pass
        self.assertEqual(self.e.get_workflow(wf2)["status"], "completed")
