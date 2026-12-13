#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.client.wasm_eval import (  # noqa: E402
    gate_wasm_adoption,
    inventory_wasm_candidates,
)


class ClientWasmEvalTest(unittest.TestCase):
    def test_gate_refuses_without_evidence(self):
        inv = inventory_wasm_candidates()
        self.assertTrue(inv["webgl2_retained"])
        self.assertFalse(inv["scaffold"])
        bare = gate_wasm_adoption("rust_wasm_decode")
        self.assertFalse(bare["allowed"])
        self.assertFalse(bare["scaffold"])
        full = gate_wasm_adoption(
            "rust_wasm_decode",
            measured_speedup=2.0,
            jank_improved=True,
            evidence_refs=["bench/decode_wasm.json"],
        )
        self.assertTrue(full["allowed"])
        self.assertFalse(full["scaffold"])
        self.assertTrue(full["webgl2_retained"])


if __name__ == "__main__":
    unittest.main()
