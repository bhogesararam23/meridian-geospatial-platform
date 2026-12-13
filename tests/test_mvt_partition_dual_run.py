#!/usr/bin/env python3
"""Dual-run MVT partition structural parity (Python vs Rust)."""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "benchmarks"))

from mvt_partition_dual_run import (  # noqa: E402
    _encode_python,
    _encode_rust,
    _geo_bin,
    _structural_compare,
    partition_fixture,
)


class MvtPartitionDualRunTest(unittest.TestCase):
    def test_python_default_and_ydown_encode(self):
        fixture = partition_fixture()
        a = _encode_python(fixture, y_coord_down=False)
        b = _encode_python(fixture, y_coord_down=True)
        self.assertGreater(len(a), 40)
        self.assertGreater(len(b), 40)
        # Same layers; coordinate packing differs with y convention.
        self.assertNotEqual(a, b)

    @unittest.skipUnless(
        _geo_bin() is not None or os.environ.get("MERIDIAN_GEO_BIN"),
        "meridian-geo release binary not built",
    )
    def test_structural_parity_vs_rust(self):
        fixture = partition_fixture()
        bin_path = _geo_bin()
        assert bin_path is not None
        py_default = _encode_python(fixture, y_coord_down=False)
        py_ydown = _encode_python(fixture, y_coord_down=True)
        rust = _encode_rust(fixture, bin_path)
        flip = _structural_compare(py_default, rust, flip_rust=True)
        noflip = _structural_compare(py_ydown, rust, flip_rust=False)
        self.assertTrue(
            flip["structural_parity"] or noflip["structural_parity"],
            msg=f"flip={flip} noflip={noflip}",
        )
        # Document: raw bytes are not the activation gate.
        self.assertNotEqual(py_default, rust)


if __name__ == "__main__":
    unittest.main()
