#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.ops.observability_failure_compose import (  # noqa: E402
    compose_observability_failure,
)


class ObservabilityFailureComposeTest(unittest.TestCase):
    def test_incomplete_without_evidence(self):
        out = compose_observability_failure(
            drill_id="drill-1",
            services=["gateway", "acquire"],
        )
        self.assertFalse(out["drill_complete"])
        self.assertFalse(out["executed"])
        self.assertFalse(out["passes_invented"])


if __name__ == "__main__":
    unittest.main()
