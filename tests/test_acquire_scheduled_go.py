#!/usr/bin/env python3
"""Scheduled Go local publishes — scheduler bridge (no network)."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.acquire import scheduled_go as SG  # noqa: E402


class ScheduledGoTest(unittest.TestCase):
    def test_skips_when_go_disabled(self):
        with TemporaryDirectory() as td:
            rep = SG.schedule_local_publishes(
                [{"dataset_id": "ds", "source_path": "a.bin"}],
                archive_root=td,
                lease_dir=Path(td) / "leases",
                require_go=True,
            )
            self.assertEqual(rep["status"], "go_not_enabled")
            self.assertFalse(rep["ok"])

    def test_runs_through_scheduler_when_go_mocked(self):
        with TemporaryDirectory() as td:
            root = Path(td)
            calls = []

            def fake_pub(**kwargs):
                calls.append(kwargs)
                return {"ok": True, "sha256": "a" * 64, "dataset_id": kwargs["dataset_id"]}

            with patch.object(SG, "use_go_acquire", return_value=True), \
                    patch.object(SG, "publish_local_file", side_effect=fake_pub):
                rep = SG.schedule_local_publishes(
                    [
                        {"dataset_id": "ds", "source_path": str(root / "a.bin")},
                        {"dataset_id": "ds", "source_path": str(root / "b.bin")},
                    ],
                    archive_root=root / "archive",
                    lease_dir=root / "leases",
                    idempo_path=root / "done.json",
                    max_inflight=2,
                )
            self.assertTrue(rep["ok"])
            self.assertEqual(rep["completed"], 2)
            self.assertEqual(len(calls), 2)


if __name__ == "__main__":
    unittest.main()
