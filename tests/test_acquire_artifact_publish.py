#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.acquire.artifact_publish import (  # noqa: E402
    plan_artifact_publication,
)


class AcquireArtifactPublishTest(unittest.TestCase):
    def test_blob_and_tile_keys(self):
        dig = "ab" * 32
        blob = plan_artifact_publication(
            job_id="j1", digests=[dig], kind="blob")
        self.assertFalse(blob["executed"])
        self.assertIn("acquire/sha256/ab/", blob["artifacts"][0]["key"])
        tile = plan_artifact_publication(
            job_id="j1", digests=[dig], kind="tile", ext="mvt")
        self.assertIn("tiles/sha256/", tile["artifacts"][0]["key"])


if __name__ == "__main__":
    unittest.main()
