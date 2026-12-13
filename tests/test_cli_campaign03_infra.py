#!/usr/bin/env python3
"""CLI smoke for Campaign 03 geo-compute / worker-registry / search-relevance."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class Campaign03InfraCliTest(unittest.TestCase):
    def test_geo_compute_plan_regions(self):
        p = subprocess.run(
            [
                sys.executable, "-m", "meridian", "geo-compute", "plan-regions",
                "--base-zoom", "6",
                # Equals form: leading '-' would otherwise look like a flag.
                "--bbox=-76,38,-75,40",
                "--max-regions", "100",
            ],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )
        self.assertEqual(p.returncode, 0, p.stderr)
        doc = json.loads(p.stdout)
        self.assertTrue(doc["ok"])
        self.assertGreater(doc["region_count"], 0)

    def test_worker_registry_roundtrip(self):
        with tempfile.TemporaryDirectory() as td:
            p = subprocess.run(
                [
                    sys.executable, "-m", "meridian", "worker-registry",
                    "register", "cli-w1", "--root", td, "--capability", "hash",
                ],
                cwd=ROOT, capture_output=True, text=True, check=False,
            )
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertTrue(json.loads(p.stdout)["ok"])
            p2 = subprocess.run(
                [
                    sys.executable, "-m", "meridian", "worker-registry",
                    "list", "--root", td,
                ],
                cwd=ROOT, capture_output=True, text=True, check=False,
            )
            self.assertEqual(p2.returncode, 0, p2.stderr)
            self.assertEqual(json.loads(p2.stdout)["live_count"], 1)

    def test_search_relevance_cli(self):
        with tempfile.TemporaryDirectory() as td:
            cases = Path(td) / "cases.json"
            cases.write_text(json.dumps([
                {
                    "query_id": "q",
                    "expected_ids": ["hit"],
                    "results": [{"entity_id": "miss"}, {"entity_id": "hit"}],
                },
            ]), encoding="utf-8")
            p = subprocess.run(
                [
                    sys.executable, "-m", "meridian", "search-relevance",
                    "--cases-json", str(cases), "--ks", "1,2",
                ],
                cwd=ROOT, capture_output=True, text=True, check=False,
            )
            self.assertEqual(p.returncode, 0, p.stderr)
            doc = json.loads(p.stdout)
            self.assertEqual(doc["hit_rates"]["hit@2"], 1.0)


if __name__ == "__main__":
    unittest.main()
