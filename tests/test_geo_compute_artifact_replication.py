#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.geo_compute.artifact_replication import (  # noqa: E402
    plan_artifact_replication,
)


class ArtifactReplicationTest(unittest.TestCase):
    def test_prefers_non_source_region(self):
        plan = plan_artifact_replication(
            artifacts=[{
                "artifact_id": "a1",
                "region_id": "eu-west",
                "content_addressed": True,
            }],
            replica_regions=["eu-west", "us-east"],
            max_replicas_per_artifact=1,
        )
        self.assertFalse(plan["activated"])
        self.assertEqual(plan["plans"][0]["replica_region_ids"], ["us-east"])


if __name__ == "__main__":
    unittest.main()
