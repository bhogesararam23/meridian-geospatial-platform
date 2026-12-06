#!/usr/bin/env python3
"""The source zip must keep meridian/archive and drop a top-level archive/."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from scripts.package_source import _skip  # noqa: E402


class PackageSkipTests(unittest.TestCase):
    def test_source_package_named_archive_is_included(self):
        path = ROOT / "meridian" / "archive" / "store.py"
        self.assertFalse(_skip(path))

    def test_top_level_archive_and_secrets_are_excluded(self):
        self.assertTrue(_skip(ROOT / "archive" / "allCountries.zip"))
        self.assertTrue(_skip(ROOT / "data" / "archive" / "x.txt"))
        self.assertTrue(_skip(ROOT / ".env"))
        self.assertTrue(_skip(ROOT / "renderer" / "node_modules" / "x.js"))


if __name__ == "__main__":
    unittest.main()
