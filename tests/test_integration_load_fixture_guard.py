#!/usr/bin/env python3
"""Guards for integration_load_fixture.py (GEO-0014) — no DB required."""
from __future__ import annotations

import importlib.util
import os
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "integration_load_fixture.py"


def _load():
    spec = importlib.util.spec_from_file_location("ilf", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


class FixtureLoadGuardTest(unittest.TestCase):
    def setUp(self):
        self._saved = {
            k: os.environ.get(k)
            for k in ("MERIDIAN_PG_DB", "MERIDIAN_PG_PORT", "MERIDIAN_PG_HOST")
        }

    def tearDown(self):
        for k, v in self._saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def test_refuses_non_test_db(self):
        mod = _load()
        os.environ["MERIDIAN_PG_DB"] = "meridian"
        os.environ["MERIDIAN_PG_PORT"] = "55434"
        with self.assertRaises(SystemExit) as cm:
            mod._refuse_pilot()
        self.assertIn("test", str(cm.exception))

    def test_refuses_pilot_port(self):
        mod = _load()
        os.environ["MERIDIAN_PG_DB"] = "meridian_integration_test"
        os.environ["MERIDIAN_PG_PORT"] = "55432"
        os.environ["MERIDIAN_PG_HOST"] = "127.0.0.1"
        with self.assertRaises(SystemExit) as cm:
            mod._refuse_pilot()
        self.assertIn("55432", str(cm.exception))

    def test_allows_integration_test_db(self):
        mod = _load()
        os.environ["MERIDIAN_PG_DB"] = "meridian_integration_test"
        os.environ["MERIDIAN_PG_PORT"] = "55434"
        os.environ["MERIDIAN_PG_HOST"] = "127.0.0.1"
        mod._refuse_pilot()  # must not raise

    def test_fixture_placetypes_map_to_valid_entity_classes(self):
        """Regression: 'locality' is a GeoNames placetype, NOT a valid
        entity_class — the entities_class_check constraint rejected it in
        CI (run 51323311253). Every placetype in places.geojson must map
        into VALID_ENTITY_CLASSES."""
        import json
        from meridian.canonical.ids import VALID_ENTITY_CLASSES
        mod = _load()
        fc = json.loads(
            (ROOT / "fixtures" / "integration" / "places.geojson")
            .read_text(encoding="utf-8"))
        placetypes = {(f.get("properties") or {}).get("placetype")
                      for f in fc.get("features") or []}
        self.assertTrue(placetypes)
        for pt in placetypes:
            cls = mod._PLACE_CLASS.get(pt, "place")
            self.assertIn(cls, VALID_ENTITY_CLASSES,
                          f"placetype {pt!r} -> entity_class {cls!r}")


if __name__ == "__main__":
    unittest.main()
