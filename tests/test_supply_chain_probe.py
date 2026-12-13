#!/usr/bin/env python3
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class SupplyChainProbeTest(unittest.TestCase):
    def test_dry_refuses_completeness(self):
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts/supply_chain_probe.py")],
            cwd=str(ROOT), capture_output=True, text=True,
        )
        self.assertEqual(proc.returncode, 2)
        doc = json.loads(proc.stdout)
        self.assertFalse(doc["complete"])
        self.assertIn("requirements.txt", doc["inventory"]["requirements_files"])
        self.assertIn("NOT complete", doc["message"])


if __name__ == "__main__":
    unittest.main()
