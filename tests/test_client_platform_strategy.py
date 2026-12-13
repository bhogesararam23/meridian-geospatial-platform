#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.client.platform_strategy import (  # noqa: E402
    gate_adoption,
    inventory_client_platforms,
    summarize_strategy,
)


class ClientPlatformStrategyTest(unittest.TestCase):
    def test_inventory_and_gate(self):
        inv = inventory_client_platforms()
        self.assertFalse(inv["rewrite_webgl2"])
        self.assertGreaterEqual(inv["candidate_count"], 5)
        blocked = gate_adoption("webgpu", measured_benefit=False)
        self.assertFalse(blocked["allowed"])
        ok = gate_adoption(
            "webgpu",
            measured_benefit=True,
            evidence_refs=["benchmarks/lab/webgpu_vs_webgl2.json"],
        )
        self.assertTrue(ok["allowed"])
        # Existing path does not require measured benefit to remain.
        retain = gate_adoption("webgl2_renderer", measured_benefit=False)
        self.assertTrue(retain["allowed"])
        roll = summarize_strategy(inv)
        self.assertIn("production_path", roll["by_status"])
        self.assertFalse(roll["wasm_eval"]["scaffold"])
        self.assertTrue(roll["wasm_eval"]["webgl2_retained"])


if __name__ == "__main__":
    unittest.main()
