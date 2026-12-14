"""Regression tests for issue #49 (silent except/pass)."""
from __future__ import annotations

import hashlib
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian import observability  # noqa: E402
from meridian.extract import adapters  # noqa: E402
from meridian.pipeline import stages  # noqa: E402
from meridian.search import rank  # noqa: E402


class AdapterImportErrorsTest(unittest.TestCase):
    def test_broken_adapter_module_recorded(self):
        name = "geoparquet"
        adapters.ADAPTERS.pop(name, None)
        adapters.ADAPTER_IMPORT_ERRORS.pop(name, None)
        try:
            with mock.patch(
                "importlib.import_module",
                side_effect=SyntaxError("broken adapter"),
            ):
                adapters._register_extended_adapter(name)
            self.assertIn(name, adapters.ADAPTER_IMPORT_ERRORS)
            self.assertIn("SyntaxError", adapters.ADAPTER_IMPORT_ERRORS[name])
            self.assertNotIn(name, adapters.ADAPTERS)
        finally:
            adapters.ADAPTER_IMPORT_ERRORS.pop(name, None)
            adapters._register_extended_adapter(name)

    def test_run_extraction_surfaces_load_error(self):
        from meridian.extract.runner import run_extraction

        name = "geoparquet"
        had = adapters.ADAPTERS.pop(name, None)
        adapters.ADAPTER_IMPORT_ERRORS[name] = "No module named 'pyarrow'"
        try:
            with self.assertRaises(ValueError) as ctx:
                run_extraction(
                    mock.Mock(),
                    b"{}",
                    dataset_id="ds",
                    adapter=name,
                    licence_domain="open",
                )
            self.assertIn("failed to load at startup", str(ctx.exception))
            self.assertIn("pyarrow", str(ctx.exception))
        finally:
            adapters.ADAPTER_IMPORT_ERRORS.pop(name, None)
            if had is not None:
                adapters.ADAPTERS[name] = had


class ProximityRankTest(unittest.TestCase):
    def setUp(self):
        observability.METRICS.clear()
        rank._proximity_score_warned = False

    def test_malformed_point_increments_counter(self):
        from meridian.search import normalize as nz

        cand = {
            "doc": {
                "entity_id": "x",
                "public_id": "p:x",
                "display_name": "X",
                "feature_type": "locality",
                "point": "not-coords",
            },
            "names": [
                {
                    "name": "X",
                    "norm": nz.normalize_text("X"),
                    "fold": nz.fold_text("X"),
                    "roman": None,
                    "kind": "primary",
                    "lang": "und",
                    "script": "latn",
                }
            ],
        }
        ranked = rank.rank_candidates(
            {"a": cand}, "X", proximity=(8.0, 47.0))
        self.assertNotIn("proximity", ranked[0]["signals"])
        self.assertGreaterEqual(
            observability.METRICS["search.rank.proximity_error"], 1)


class ArchiveFallbackScanTest(unittest.TestCase):
    def test_scan_finds_orphan_blob_and_increments_metric(self):
        observability.METRICS.clear()
        payload = b'{"type":"FeatureCollection","features":[]}'
        sha = hashlib.sha256(payload).hexdigest()
        with tempfile.TemporaryDirectory() as tmp:
            orphan = Path(tmp) / "legacy" / "orphan.geojson"
            orphan.parent.mkdir(parents=True)
            orphan.write_bytes(payload)
            found = stages._scan_archive_for_sha(tmp, sha)
            self.assertEqual(found, orphan)
            self.assertGreaterEqual(
                observability.METRICS["pipeline.archive_fallback_scan"], 1)
            self.assertGreaterEqual(
                observability.METRICS["pipeline.archive_fallback_scan_hit"], 1)


if __name__ == "__main__":
    unittest.main()