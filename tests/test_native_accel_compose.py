#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.native_accel_compose import compose_native_accel  # noqa: E402


class NativeAccelComposeTest(unittest.TestCase):
    def test_compose_refuses_adoption(self):
        out = compose_native_accel(
            simd_cases=[{
                "kernel_id": "haversine",
                "scalar_ns_per_op": 100.0,
                "simd_ns_per_op": 40.0,
                "evidence_refs": ["bench-1"],
            }],
            cxx_cases=[{
                "component_id": "tile_encode",
                "rust_ns_per_op": 200.0,
                "cxx_ns_per_op": 80.0,
                "ffi_overhead_ns": 50.0,
                "evidence_refs": ["bench-2"],
            }],
        )
        self.assertFalse(out["simd_adopted"])
        self.assertFalse(out["cxx_scaffold"])
        self.assertTrue(out["any_simd_allowed"])
        self.assertFalse(out["any_cxx_allowed"])  # FFI erodes gain below 2x


if __name__ == "__main__":
    unittest.main()
