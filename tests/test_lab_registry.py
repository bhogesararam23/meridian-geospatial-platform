"""Performance lab registry integrity."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from benchmarks.lab_registry import check_scripts, registry_doc  # noqa: E402


class LabRegistryTest(unittest.TestCase):
    def test_entries_nonempty(self):
        doc = registry_doc()
        self.assertGreaterEqual(doc["entry_count"], 8)
        ids = {e["id"] for e in doc["entries"]}
        self.assertIn("mrgbin_server", ids)

    def test_scripts_exist(self):
        c = check_scripts()
        self.assertTrue(c["ok"], c.get("missing"))


if __name__ == "__main__":
    unittest.main()
