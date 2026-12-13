#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.client.decode_offload_plan import (  # noqa: E402
    plan_decode_offload,
)


class ClientDecodeOffloadPlanTest(unittest.TestCase):
    def test_retain_without_timings(self):
        plan = plan_decode_offload()
        self.assertEqual(plan["recommendation"], "retain_main_thread")
        self.assertFalse(plan["rewrite_webgl2"])

    def test_prototype_with_speedup(self):
        plan = plan_decode_offload(
            main_thread_decode_ms_p50=20.0,
            worker_decode_ms_p50=10.0,
            evidence_refs=["renderer/bench/decode_bench.mjs"],
        )
        self.assertEqual(plan["recommendation"], "prototype_worker_decode")
        self.assertAlmostEqual(plan["speedup"], 2.0)


if __name__ == "__main__":
    unittest.main()
