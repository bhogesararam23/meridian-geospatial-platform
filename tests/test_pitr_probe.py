"""PITR probe honesty: conf alone is not complete."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class PitrProbeTest(unittest.TestCase):
    def test_conf_without_drill_not_complete(self):
        with tempfile.TemporaryDirectory() as td:
            conf = Path(td) / "postgresql.conf"
            conf.write_text(
                "wal_level = replica\narchive_mode = on\n"
                "archive_command = 'test %p %f'\n",
                encoding="utf-8",
            )
            r = subprocess.run(
                [sys.executable, str(ROOT / "scripts/pitr_probe.py"),
                 "--conf", str(conf)],
                capture_output=True, text=True, cwd=str(ROOT),
            )
            self.assertEqual(r.returncode, 2)
            doc = json.loads(r.stdout)
            self.assertFalse(doc["complete"])
            self.assertTrue(doc["archive_config_looks_enabled"])

    def test_drill_evidence_marks_complete(self):
        with tempfile.TemporaryDirectory() as td:
            drill = Path(td) / "drill.log"
            drill.write_text("recovered to 2026-12-13T00:00:00Z ok\n",
                             encoding="utf-8")
            r = subprocess.run(
                [sys.executable, str(ROOT / "scripts/pitr_probe.py"),
                 "--drill-evidence", str(drill)],
                capture_output=True, text=True, cwd=str(ROOT),
            )
            self.assertEqual(r.returncode, 0)
            doc = json.loads(r.stdout)
            self.assertTrue(doc["complete"])


if __name__ == "__main__":
    unittest.main()
