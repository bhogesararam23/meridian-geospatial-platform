#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.ops.worker_observability import (  # noqa: E402
    WORKER_SIGNALS,
    plan_worker_observability,
    score_worker_observability,
)


class WorkerObservabilityTest(unittest.TestCase):
    def test_plan_and_score(self):
        plan = plan_worker_observability()
        self.assertFalse(plan["message_bus"])
        self.assertGreaterEqual(plan["service_count"], 2)
        empty = score_worker_observability(plan, {})
        self.assertFalse(empty["worker_complete"])
        # Fill all signal ids across services + worker extras
        ev = {}
        for svc in plan["services"]:
            for s in svc["signals"]:
                ev[s["id"]] = True
        for sid in WORKER_SIGNALS:
            ev[sid] = True
        # score_observability may nest by service — also pass flat
        full = score_worker_observability(plan, ev)
        self.assertTrue(full["worker_complete"])


if __name__ == "__main__":
    unittest.main()
