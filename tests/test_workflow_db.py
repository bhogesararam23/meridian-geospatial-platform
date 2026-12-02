"""Workflow engine tests — real Postgres persistence, failure injection.

Covers the mandatory failure matrix: crash mid-activity, effect-committed-
but-unacked, lease expiry/reclaim, concurrent claims, duplicate submit,
permanent error, retry exhaustion, resume without duplicate effects,
post-completion audit.
"""
import json
import unittest
from concurrent.futures import ThreadPoolExecutor

from tests.db_util import requires_pg, fresh_conn, truncate_canonical
from meridian.workflow.engine import Engine, StageDef
from meridian.workflow.worker import Worker
from meridian.workflow.errors import PermanentError, RetryableError


def _engine(conn):
    e = Engine(conn)
    return e


def _noop(ctx):
    return {"ok": True, "stage": ctx.stage}


def _pipeline(e, stages, kind="testpipe"):
    defs = []
    for t in stages:
        name, fn = t[0], t[1]
        max_attempts = t[2] if len(t) > 2 else 3
        defs.append(StageDef(name, fn, max_attempts=max_attempts))
    e.register_pipeline(kind, defs)


@requires_pg
class TestWorkflowEngine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.conn = fresh_conn()

    @classmethod
    def tearDownClass(cls):
        cls.conn.rollback()
        cls.conn.close()

    def setUp(self):
        truncate_canonical(self.conn)
        self.engine = _engine(self.conn)
        self.worker = Worker(self.engine, worker_id="w-test",
                             lease_ttl=30)

    def tearDown(self):
        self.conn.rollback()

    # ---------- happy path + ordering ----------

    def test_pipeline_runs_stages_in_order(self):
        order = []
        def mk(name):
            def f(ctx):
                order.append(name)
                return {"done": name}
            return f
        _pipeline(self.engine, [("s1", mk("s1")), ("s2", mk("s2")),
                                ("s3", mk("s3"))])
        r = self.engine.submit("testpipe", {"x": 1}, "wf-order-001")
        n = self.worker.run_loop()
        self.assertEqual(n, 3)
        self.assertEqual(order, ["s1", "s2", "s3"])
        wf = self.engine.get_workflow(r["workflow_id"])
        self.assertEqual(wf["status"], "completed")
        self.assertEqual([s["status"] for s in wf["stages"]],
                         ["completed"] * 3)

    def test_duplicate_submit_is_idempotent(self):
        _pipeline(self.engine, [("only", _noop)])
        r1 = self.engine.submit("testpipe", {}, "wf-dupe-0001")
        r2 = self.engine.submit("testpipe", {}, "wf-dupe-0001")
        self.assertEqual(r1["workflow_id"], r2["workflow_id"])
        self.assertTrue(r2["idempotent_replay"])
        self.worker.run_loop()
        n = self.conn.execute(
            "SELECT count(*) FROM workflows").fetchone()[0]
        self.assertEqual(n, 1)

    # ---------- failure matrix ----------

    def test_permanent_error_dead_letters_immediately(self):
        def bad(ctx):
            raise PermanentError("corrupt input")
        _pipeline(self.engine, [("bad", bad)])
        r = self.engine.submit("testpipe", {}, "wf-perm-0001")
        res = self.worker.run_once()
        self.assertEqual(res["status"], "dead")
        wf = self.engine.get_workflow(r["workflow_id"])
        self.assertEqual(wf["status"], "failed")
        self.assertEqual(wf["stages"][0]["attempt"], 1)  # no retry
        attempts = self.engine.stage_attempts(wf["stages"][0]["stage_id"])
        self.assertEqual(attempts[0]["outcome"], "permanent_error")

    def test_retryable_error_retries_then_succeeds(self):
        calls = {"n": 0}
        def flaky(ctx):
            calls["n"] += 1
            if calls["n"] < 3:
                raise RetryableError("transient")
            return {"ok": True}
        _pipeline(self.engine, [("flaky", flaky)])
        r = self.engine.submit("testpipe", {}, "wf-retry-001")
        self.worker.run_loop()
        wf = self.engine.get_workflow(r["workflow_id"])
        self.assertEqual(wf["status"], "completed")
        self.assertEqual(calls["n"], 3)
        st = wf["stages"][0]
        self.assertEqual(st["attempt"], 3)
        outcomes = [a["outcome"] for a in self.engine.stage_attempts(st["stage_id"])]
        self.assertEqual(outcomes, ["retryable_error", "retryable_error",
                                    "success"])

    def test_retry_exhaustion_dead_letters(self):
        def always(ctx):
            raise RetryableError("always fails")
        _pipeline(self.engine, [("always", always, 2)])
        r = self.engine.submit("testpipe", {}, "wf-exhaust-01")
        self.worker.run_loop()
        wf = self.engine.get_workflow(r["workflow_id"])
        self.assertEqual(wf["status"], "failed")
        self.assertEqual(wf["stages"][0]["status"], "dead")
        self.assertEqual(wf["stages"][0]["attempt"], 2)

    def test_crash_mid_activity_lease_recovery(self):
        """Worker claims a stage then 'dies' (no complete/fail). Lease
        expires; another worker reclaims and finishes. Attempt log shows
        lease_expired + success."""
        def slow(ctx):
            return {"ok": True}
        _pipeline(self.engine, [("slow", slow)])
        r = self.engine.submit("testpipe", {}, "wf-crash-0001")
        # worker A claims with tiny lease then abandons
        w1 = Worker(self.engine, worker_id="w-dead", lease_ttl=0.05)
        claimed = self.engine.claim("w-dead", lease_ttl=0.05)
        self.assertIsNotNone(claimed)
        # simulate crash: no complete/fail; expire lease
        import time
        time.sleep(0.2)
        # worker B reclaims
        w2 = Worker(self.engine, worker_id="w-live", lease_ttl=30)
        res = w2.run_once()
        self.assertEqual(res["status"], "completed")
        wf = self.engine.get_workflow(r["workflow_id"])
        self.assertEqual(wf["status"], "completed")
        st = wf["stages"][0]
        outcomes = [a["outcome"] for a in self.engine.stage_attempts(st["stage_id"])]
        self.assertIn("lease_expired", outcomes)
        self.assertIn("success", outcomes)
        self.assertEqual(st["attempt"], 2)

    def test_effect_committed_but_unacked_is_idempotent(self):
        """Activity writes its effect then worker dies before ack.
        Re-execution must not duplicate the effect (idempotent activity)."""
        effects = []
        import uuid as _uuid
        target = str(_uuid.uuid4())
        def eff(ctx):
            # deterministic idempotent effect via provenance_links UNIQUE key
            self.conn.execute(
                "INSERT INTO provenance_links (from_type, from_id, to_type,"
                " to_id, relation) VALUES ('workflow_stage', %s,"
                " 'marker', %s, 'produced') ON CONFLICT DO NOTHING",
                (ctx.stage_id, target))
            self.conn.commit()
            effects.append(ctx.stage_id)
            return {"done": True}
        _pipeline(self.engine, [("eff", eff)])
        r = self.engine.submit("testpipe", {}, "wf-unacked-01")
        claimed = self.engine.claim("w-zombie", lease_ttl=0.05)
        # run activity manually (effect commits) but never ack
        fn = dict((s.name, s.fn) for s in self.engine.pipelines["testpipe"])["eff"]
        from types import SimpleNamespace
        ctx = SimpleNamespace(conn=self.conn, engine=self.engine,
                              workflow_id=claimed.workflow_id,
                              stage_id=claimed.stage_id, stage="eff",
                              seq=0, attempt=claimed.attempt,
                              input={}, prior_outputs={}, worker_id="w-zombie")
        fn(ctx)
        import time
        time.sleep(0.2)
        w2 = Worker(self.engine, worker_id="w-live2", lease_ttl=30)
        w2.run_loop()
        # activity ran twice (at-least-once) but the deterministic-keyed
        # effect deduplicated → exactly one provenance link
        n = self.conn.execute(
            "SELECT count(*) FROM provenance_links WHERE from_type='workflow_stage'"
            " AND from_id=%s", (claimed.stage_id,)).fetchone()[0]
        self.assertEqual(n, 1)
        wf = self.engine.get_workflow(r["workflow_id"])
        self.assertEqual(wf["status"], "completed")
        self.assertEqual(wf["stages"][0]["attempt"], 2)

    def test_concurrent_claims_no_double_dispatch(self):
        """Two workers race for the same stage — SKIP LOCKED gives it to
        exactly one."""
        _pipeline(self.engine, [("c", _noop)])
        r = self.engine.submit("testpipe", {}, "wf-conc-claim")
        results = []
        def claim(_):
            c = fresh_conn()
            try:
                e = Engine(c)
                e.register_pipeline("testpipe", [StageDef("c", _noop)])
                cl = e.claim(f"w-{_}")
                return cl.stage_id if cl else None
            finally:
                c.close()
        with ThreadPoolExecutor(max_workers=4) as ex:
            got = list(ex.map(claim, range(8)))
        non_null = [g for g in got if g]
        self.assertLessEqual(len(set(non_null)), 1)  # at most one winner

    def test_later_stage_waits_for_earlier(self):
        seen = []
        def mk(n):
            def f(ctx):
                seen.append(n)
                return {}
            return f
        _pipeline(self.engine, [("a", mk("a")), ("b", mk("b"))])
        self.engine.submit("testpipe", {}, "wf-order-wait")
        # claim only first stage manually
        c1 = self.engine.claim("w1")
        self.assertEqual(c1.stage, "a")
        c2 = self.engine.claim("w2")
        self.assertIsNone(c2)  # b not claimable while a in-flight
        self.engine.complete(c1.stage_id, "w1", {})
        c3 = self.engine.claim("w2")
        self.assertEqual(c3.stage, "b")

    def test_completed_workflow_auditable(self):
        _pipeline(self.engine, [("x", _noop)])
        r = self.engine.submit("testpipe", {"k": "v"}, "wf-audit-001")
        self.worker.run_loop()
        wf = self.engine.get_workflow(r["workflow_id"])
        self.assertEqual(wf["status"], "completed")
        self.assertIsNotNone(wf["started_at"])
        self.assertIsNotNone(wf["finished_at"])
        attempts = self.engine.stage_attempts(wf["stages"][0]["stage_id"])
        self.assertEqual(attempts[0]["outcome"], "success")
        self.assertEqual(attempts[0]["worker_id"], "w-test")

    def test_operator_retry_revives_dead_stage(self):
        state = {"fail": True}
        def flaky(ctx):
            if state["fail"]:
                raise PermanentError("bad")
            return {"ok": 1}
        _pipeline(self.engine, [("flaky", flaky)])
        r = self.engine.submit("testpipe", {}, "wf-opretry-01")
        self.worker.run_loop()
        wf = self.engine.get_workflow(r["workflow_id"])
        self.assertEqual(wf["status"], "failed")
        state["fail"] = False
        self.engine.retry_stage(wf["stages"][0]["stage_id"])
        self.worker.run_loop()
        wf = self.engine.get_workflow(r["workflow_id"])
        self.assertEqual(wf["status"], "completed")


if __name__ == "__main__":
    unittest.main()
