"""Rate-limit reserve analytical helpers."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.gateway.reserve_analysis import (  # noqa: E402
    compare_reserves,
    compare_worker_reserves,
    expected_db_claims,
    multi_worker_claim_model,
    abuse_burst_model,
    fairness_score,
    summarize_trial,
    write_amplification,
)


class ReserveAnalysisTest(unittest.TestCase):
    def test_reserve_1(self):
        self.assertEqual(expected_db_claims(100, 1), 100)
        self.assertAlmostEqual(write_amplification(100, 1), 1.0)

    def test_reserve_8(self):
        self.assertEqual(expected_db_claims(100, 8), 13)
        self.assertLess(write_amplification(100, 8), 0.2)

    def test_compare(self):
        doc = compare_reserves(200, [1, 4, 8])
        self.assertEqual(doc["allowed"], 200)
        self.assertEqual(len(doc["rows"]), 3)
        self.assertGreater(
            doc["rows"][0]["db_claims"], doc["rows"][-1]["db_claims"])

    def test_multi_worker_model(self):
        m = multi_worker_claim_model(
            50, workers=4, reserve=8, limit=100)
        self.assertEqual(m["total_demand"], 200)
        self.assertEqual(m["granted"], 100)
        self.assertEqual(m["denied"], 100)
        self.assertEqual(m["db_claims"], 13)
        self.assertEqual(m["fair_share_floor"], 25)

    def test_compare_worker_reserves(self):
        doc = compare_worker_reserves(
            workers=4, requests_per_worker=50, limit=100,
            reserves=[1, 8])
        self.assertEqual(len(doc["rows"]), 2)
        self.assertGreater(
            doc["rows"][0]["db_claims"], doc["rows"][1]["db_claims"])

    def test_summarize_trial(self):
        trial = {
            "workers": 4,
            "per_worker": 80,
            "limit": 100,
            "reserve": 8,
            "allowed": 100,
            "denied": 220,
            "db_count": 100,
            "ok_strict": True,
            "worker_results": [
                {"allowed": 80, "denied": 0},
                {"allowed": 20, "denied": 60},
                {"allowed": 0, "denied": 80},
                {"allowed": 0, "denied": 80},
            ],
        }
        s = summarize_trial(trial)
        self.assertTrue(s["ok"])
        self.assertTrue(s["allowed_matches_limit"])
        self.assertTrue(s["denied_matches_model"])
        self.assertEqual(s["worker_imbalance"], 80)
        self.assertTrue(s["production_default_unchanged"])
        self.assertIsNotNone(s["fairness"]["score"])
        self.assertLess(s["fairness"]["score"], 1.0)
        fair = fairness_score([25, 25, 25, 25], fair_share_floor=25)
        self.assertEqual(fair["score"], 1.0)
        self.assertEqual(fair["workers_below_fair_share_floor"], 0)
        burst = abuse_burst_model(
            limit=100, reserve=8, attacker_workers=4, honest_workers=4)
        self.assertEqual(burst["attacker_burst_capacity"], 32)
        self.assertEqual(burst["residual_for_honest"], 68)
        self.assertTrue(burst["production_default_unchanged"])

    def test_cli_reserve_abuse_model(self):
        import json
        import subprocess
        out = subprocess.check_output(
            [
                sys.executable, "-m", "meridian", "usage", "reserve-abuse-model",
                "--limit", "100", "--reserve", "8",
                "--attacker-workers", "4", "--honest-workers", "4",
            ],
            cwd=str(ROOT),
            text=True,
        )
        doc = json.loads(out)
        self.assertEqual(doc["attacker_burst_capacity"], 32)
        self.assertTrue(doc["production_default_unchanged"])

    def test_cli_reserve_trial_summarize(self):
        import json
        import subprocess
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "trial.json"
            path.write_text(json.dumps({
                "workers": 2, "per_worker": 10, "limit": 10,
                "reserve": 1, "allowed": 10, "denied": 10,
            }) + "\n", encoding="utf-8")
            out = subprocess.check_output(
                [
                    sys.executable, "-m", "meridian", "usage",
                    "reserve-trial-summarize",
                    "--trial-json", str(path),
                ],
                cwd=str(ROOT),
                text=True,
            )
            doc = json.loads(out)
            self.assertTrue(doc["ok"])
            self.assertTrue(doc["production_default_unchanged"])


if __name__ == "__main__":
    unittest.main()
