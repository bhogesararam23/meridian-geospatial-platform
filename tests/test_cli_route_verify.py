#!/usr/bin/env python3
"""CLI route-verify plan/compose (no PostGIS)."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class CliRouteVerifyTest(unittest.TestCase):
    def test_plan(self):
        out = subprocess.check_output(
            [sys.executable, "-m", "meridian", "route-verify", "plan"],
            cwd=str(ROOT),
            text=True,
        )
        doc = json.loads(out)
        ids = {s["id"] for s in doc["suites"]}
        self.assertEqual(
            ids,
            {"turn", "oneway", "disconnected", "long_distance",
             "map_match", "alternatives"})
        self.assertIn("sparse_fixtures", doc)

    def test_compose(self):
        with tempfile.TemporaryDirectory() as td:
            disc = Path(td) / "d.json"
            disc.write_text(json.dumps([
                {"ok": True, "expect_unreachable": True, "reachable": False},
            ]), encoding="utf-8")
            out = subprocess.check_output(
                [
                    sys.executable, "-m", "meridian", "route-verify", "compose",
                    "--disconnected-json", str(disc),
                ],
                cwd=str(ROOT),
                text=True,
            )
            doc = json.loads(out)
            self.assertTrue(doc["ok"])
            self.assertEqual(doc["section_count"], 1)


if __name__ == "__main__":
    unittest.main()
