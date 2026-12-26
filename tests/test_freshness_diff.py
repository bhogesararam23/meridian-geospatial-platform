"""Tests for snapshot feature-level diff and staleness warnings (GEO-0015 / Workstream J)."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import datetime, UTC
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.freshness import (  # noqa: E402
    dataset_cadence_staleness,
    diff_geojson_snapshots,
    evaluate_staleness,
)


class FreshnessDiffAndStalenessTest(unittest.TestCase):
    def test_evaluate_staleness_fresh_aging_stale_unknown(self):
        now = datetime(2026, 12, 21, 12, 0, tzinfo=UTC)
        self.assertEqual(evaluate_staleness("2026-12-20T12:00:00Z", "daily", now=now)["status"], "fresh")
        self.assertEqual(evaluate_staleness("2026-12-10T12:00:00Z", "weekly", now=now)["status"], "aging")
        self.assertEqual(evaluate_staleness("2025-01-01T00:00:00Z", "annual", now=now)["status"], "stale")
        self.assertEqual(evaluate_staleness(None, "daily", now=now)["status"], "unknown")
        self.assertEqual(evaluate_staleness("2026-12-20T12:00:00Z", "irregular", now=now)["status"], "unknown")

    def test_dataset_cadence_staleness_does_not_invent_probe_success(self):
        now = datetime(2026, 12, 21, 12, 0, tzinfo=UTC)
        missing = dataset_cadence_staleness({}, now=now)
        self.assertEqual(missing["status"], "unknown")
        self.assertEqual(missing["probe"], "not_performed")
        aging = dataset_cadence_staleness({
            "dates": {"last_updated": "2026-01-28"},
            "access": {"update_cadence": "annual"},
        }, now=now)
        self.assertEqual(aging["probe"], "not_performed")
        self.assertIn(aging["status"], ("fresh", "aging", "stale"))
        self.assertEqual(aging["observed_at"], "2026-01-28")

    def test_diff_geojson_snapshots_detects_added_removed_modified(self):
        fc1 = {
            "type": "FeatureCollection",
            "features": [
                {"type": "Feature", "id": "PV20", "properties": {"naam": "Groningen"}, "geometry": None},
                {"type": "Feature", "id": "PV21", "properties": {"naam": "Fryslân"}, "geometry": None},
                {"type": "Feature", "id": "PV22", "properties": {"naam": "Old"}, "geometry": None},
            ],
        }
        fc2 = {
            "type": "FeatureCollection",
            "features": [
                {"type": "Feature", "id": "PV20", "properties": {"naam": "Groningen"}, "geometry": None},
                {"type": "Feature", "id": "PV21", "properties": {"naam": "Friesland"}, "geometry": None},
                {"type": "Feature", "id": "PV26", "properties": {"naam": "Utrecht"}, "geometry": None},
            ],
        }
        with tempfile.TemporaryDirectory() as td:
            p1 = Path(td) / "v1.geojson"
            p2 = Path(td) / "v2.geojson"
            p1.write_text(json.dumps(fc1), encoding="utf-8")
            p2.write_text(json.dumps(fc2), encoding="utf-8")
            d = diff_geojson_snapshots(p1, p2)
            self.assertFalse(d["identical_bytes"])
            self.assertEqual(d["added"], 1)
            self.assertEqual(d["removed"], 1)
            self.assertEqual(d["modified"], 1)
            self.assertEqual(d["unchanged"], 1)
            self.assertEqual(d["added_ids_sample"], ["PV26"])
            self.assertEqual(d["removed_ids_sample"], ["PV22"])
            self.assertEqual(d["modified_ids_sample"], ["PV21"])


if __name__ == "__main__":
    unittest.main()
