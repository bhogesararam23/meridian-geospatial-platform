"""Serving rebuild 1.3 checklist is dry-run only."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.serving_rebuild_1_3_checklist import checklist  # noqa: E402


class ServingRebuildChecklistTest(unittest.TestCase):
    def test_forbids_activation(self):
        c = checklist()
        self.assertEqual(c["activation"], "forbidden_in_this_script")
        self.assertEqual(c["build_version_target"], "1.3")
        self.assertIn("activate", " ".join(c["do_not"]).lower())


if __name__ == "__main__":
    unittest.main()
