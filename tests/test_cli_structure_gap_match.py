#!/usr/bin/env python3
"""CLI smoke for coverage structure-gap-match (no DB)."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class StructureGapMatchCliTest(unittest.TestCase):
    def test_cli_matches_structure_gap(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            structure = {
                "ok": False,
                "generation_id": "g-cli",
                "edge_qc": {"issue_count": 3},
                "turn_qc": {"issue_count": 1},
            }
            subs = {
                "subscriptions": [
                    {
                        "id": "de-roads",
                        "bbox": [-75.8, 38.4, -75.0, 39.9],
                        "layers": ["roads"],
                    },
                    {
                        "id": "far",
                        "bbox": [-120.0, 30.0, -119.0, 31.0],
                        "layers": ["roads"],
                    },
                ]
            }
            s_path = td / "structure.json"
            sub_path = td / "subs.json"
            s_path.write_text(json.dumps(structure), encoding="utf-8")
            sub_path.write_text(json.dumps(subs), encoding="utf-8")
            proc = subprocess.run(
                [
                    sys.executable, "-m", "meridian.cli", "coverage",
                    "structure-gap-match",
                    "--structure-json", str(s_path),
                    "--subscriptions-json", str(sub_path),
                    "--event-bbox=-75.7,38.5,-75.1,39.5",
                ],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            out = json.loads(proc.stdout)
            self.assertTrue(out["structure_issues"])
            self.assertEqual(out["hit_count"], 1)
            self.assertEqual(out["hits"][0]["subscription_id"], "de-roads")
            self.assertEqual(out["edge_issue_count"], 3)


if __name__ == "__main__":
    unittest.main()
