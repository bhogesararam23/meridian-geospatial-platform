"""Wheel/sdist package data: canonical schemas and SQL migrations."""
from __future__ import annotations

import importlib.resources
import unittest
from pathlib import Path

from meridian.canonical import schema_check
from meridian.db import MIGRATIONS_DIR


class PackagingDataTests(unittest.TestCase):
    def test_migrations_dir_on_disk(self):
        self.assertTrue(MIGRATIONS_DIR.is_dir(), MIGRATIONS_DIR)
        sql = sorted(MIGRATIONS_DIR.glob("*.sql"))
        self.assertGreaterEqual(len(sql), 20)
        self.assertEqual(sql[0].name, "0001_canonical_core.sql")

    def test_schemas_listed(self):
        names = schema_check.schema_names()
        self.assertGreaterEqual(len(names), 18)
        self.assertTrue(all(n.endswith(".schema.json") for n in names))

    def test_package_data_via_importlib_resources(self):
        root = importlib.resources.files("meridian")
        migration_names = [
            p.name
            for p in root.joinpath("migrations").iterdir()
            if p.name.endswith(".sql")
        ]
        self.assertIn("0001_canonical_core.sql", migration_names)
        schema_names = [
            p.name
            for p in root.joinpath("canonical", "schema").iterdir()
            if p.name.endswith(".schema.json")
        ]
        self.assertGreaterEqual(len(schema_names), 18)


if __name__ == "__main__":
    unittest.main()