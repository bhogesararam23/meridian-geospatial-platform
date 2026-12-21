"""Tests for 6-tier entity-resolution classification (GEO-0015 / Workstream D)."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.match.engine import MATCH_TIERS, classify_match_tier  # noqa: E402


class MatchTierClassificationTest(unittest.TestCase):
    def test_all_six_tiers_reachable(self):
        seen = set()

        # 1. insufficient_evidence
        r = classify_match_tier(
            0.0, {"external_id": None, "name": None, "feature_class": None, "geometry": None}
        )
        self.assertEqual(r["tier"], "insufficient_evidence")
        self.assertFalse(r["auto_merge_allowed"])
        seen.add(r["tier"])

        # 2. exact_identity
        r = classify_match_tier(
            0.96, {"external_id": 1.0, "name": 0.95, "feature_class": 1.0, "geometry": 0.9}
        )
        self.assertEqual(r["tier"], "exact_identity")
        self.assertFalse(r["auto_merge_allowed"])
        self.assertTrue(r["proposal_eligible"])
        seen.add(r["tier"])

        # 3. strong_match
        r = classify_match_tier(
            0.88, {"external_id": None, "name": 0.95, "feature_class": 1.0, "geometry": 0.85}
        )
        self.assertEqual(r["tier"], "strong_match")
        self.assertFalse(r["auto_merge_allowed"])
        self.assertTrue(r["proposal_eligible"])
        seen.add(r["tier"])

        # 4. probable_match
        r = classify_match_tier(
            0.68, {"external_id": None, "name": 0.8, "feature_class": 1.0, "geometry": 0.3}
        )
        self.assertEqual(r["tier"], "probable_match")
        self.assertFalse(r["auto_merge_allowed"])
        self.assertFalse(r["proposal_eligible"])
        seen.add(r["tier"])

        # 5. ambiguous_match (close runner-up OR uncorroborated high score)
        r = classify_match_tier(
            0.85,
            {"external_id": None, "name": 1.0, "feature_class": 1.0, "geometry": 0.7},
            runner_up_score=0.81,
        )
        self.assertEqual(r["tier"], "ambiguous_match")
        self.assertFalse(r["auto_merge_allowed"])
        self.assertFalse(r["proposal_eligible"])
        seen.add(r["tier"])

        # Uncorroborated homonym ("Springfield trap") -> ambiguous_match
        r_hom = classify_match_tier(
            0.95, {"external_id": None, "name": 1.0, "feature_class": 1.0, "geometry": None}
        )
        self.assertEqual(r_hom["tier"], "ambiguous_match")
        self.assertFalse(r_hom["proposal_eligible"])

        # 6. distinct
        r = classify_match_tier(
            0.22, {"external_id": 0.0, "name": 0.3, "feature_class": 1.0, "geometry": 0.0}
        )
        self.assertEqual(r["tier"], "distinct")
        self.assertFalse(r["auto_merge_allowed"])
        seen.add(r["tier"])

        self.assertEqual(seen, set(MATCH_TIERS))


if __name__ == "__main__":
    unittest.main()
