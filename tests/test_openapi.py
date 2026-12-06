"""GEO-0011 M9-L: curated OpenAPI spec — uniqueness, coverage of
first-party routes, and freshness of the committed snapshot."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

REQUIRED_PATHS = [
    "/health", "/v1/system/health", "/v1/system/capabilities",
    "/v1/data/datasets", "/v1/data/releases", "/v1/data/coverage",
    "/v1/data/coverage/grid", "/v1/data/coverage/gaps",
    "/v1/data/coverage/cells", "/v1/data/coverage/attribution",
    "/v1/data/regions", "/v1/data/regions/{region_id}",
    "/v1/data/regions/{region_id}/package",
    "/v1/data/freshness", "/v1/data/raster", "/v1/styles",
    "/v1/search", "/v1/geocode/{rest}", "/v1/autocomplete",
    "/v1/routing/{rest}", "/v1/tiles/{rest}", "/v1/raster/{rest}",
    "/v1/usage",
]


class OpenApiSpecTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from meridian.gateway.server import app
        cls.spec = app.openapi()

    def test_operation_ids_unique(self):
        ids = [op.get("operationId")
               for p in self.spec["paths"].values()
               for op in p.values()]
        self.assertEqual(len(ids), len(set(ids)))

    def test_required_paths_present(self):
        for p in REQUIRED_PATHS:
            self.assertIn(p, self.spec["paths"], p)

    def test_openapi_version_3x(self):
        self.assertTrue(self.spec["openapi"].startswith("3."))

    def test_committed_snapshot_matches_app(self):
        """docs/api/openapi.json must be regenerated when routes change
        (scripts/export_openapi.py)."""
        snap = ROOT / "docs" / "api" / "openapi.json"
        self.assertTrue(snap.is_file(),
                        "run scripts/export_openapi.py")
        committed = json.loads(snap.read_text(encoding="utf-8"))
        self.assertEqual(committed["paths"].keys(),
                         self.spec["paths"].keys())


if __name__ == "__main__":
    unittest.main()
