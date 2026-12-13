#!/usr/bin/env python3
"""routing_package workflow stage: skip unless publish_package is set."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.routing.jobs import routing_package, routing_pipelines  # noqa: E402


class RoutingPackageStageTest(unittest.TestCase):
    def test_skipped_by_default(self):
        ctx = SimpleNamespace(
            input={},
            prior_outputs={"routing_activate": {
                "generation_id": "11111111-1111-1111-1111-111111111111"}},
            workflow_id="wf-test",
            conn=None,
        )
        out = routing_package(ctx)
        self.assertTrue(out["skipped"])

    def test_pipeline_includes_package_stage(self):
        names = [s.name for s in routing_pipelines()["routing_graph"]]
        self.assertEqual(names[-1], "routing_package")
        self.assertIn("routing_activate", names)


if __name__ == "__main__":
    unittest.main()
