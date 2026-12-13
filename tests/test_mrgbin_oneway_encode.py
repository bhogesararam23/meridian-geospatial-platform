"""MRGBIN oneway u8 encoding matches format contract and TIGER unknown→both."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "benchmarks"))

from export_mrgbin import _oneway_u8  # noqa: E402


class MrgbinOnewayEncodeTest(unittest.TestCase):
    def test_contract_values(self):
        self.assertEqual(_oneway_u8("yes"), 1)
        self.assertEqual(_oneway_u8("reverse"), 2)
        self.assertEqual(_oneway_u8("no"), 0)
        self.assertEqual(_oneway_u8("unknown"), 0)
        self.assertEqual(_oneway_u8(""), 0)

    def test_tiger_unknown_is_bidirectional_byte(self):
        # TIGER admission always writes oneway='unknown' (no direction field).
        # Export must not invent Forward/Reverse — byte 0 → both arcs.
        self.assertEqual(_oneway_u8("unknown"), 0)


if __name__ == "__main__":
    unittest.main()
