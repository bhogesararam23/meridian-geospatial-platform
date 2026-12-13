#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.native_simd_eval import (  # noqa: E402
    evaluate_cxx_case,
    evaluate_simd_case,
    inventory_native_accel,
)


class NativeSimdEvalTest(unittest.TestCase):
    def test_gates(self):
        inv = inventory_native_accel()
        self.assertFalse(inv["simd_adopted"])
        self.assertFalse(inv["cxx_scaffold"])
        blocked = evaluate_simd_case(kernel_id="haversine")
        self.assertFalse(blocked["allowed"])
        ok = evaluate_simd_case(
            kernel_id="haversine",
            scalar_ns_per_op=100.0,
            simd_ns_per_op=40.0,
            evidence_refs=["bench.json"],
        )
        self.assertTrue(ok["allowed"])
        self.assertFalse(ok["simd_adopted"])
        cxx = evaluate_cxx_case(
            component_id="rdp",
            rust_ns_per_op=100.0,
            cxx_ns_per_op=30.0,
            ffi_overhead_ns=50.0,
            evidence_refs=["bench.json"],
            min_speedup=2.0,
        )
        # net = 100/(30+50)=1.25 < 2.0
        self.assertFalse(cxx["allowed"])
        self.assertFalse(cxx["cxx_scaffold"])


if __name__ == "__main__":
    unittest.main()
