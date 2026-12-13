"""TLS probe honesty: files alone are not complete."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class TlsProbeTest(unittest.TestCase):
    def test_files_without_url_not_complete(self):
        with tempfile.TemporaryDirectory() as td:
            cert = Path(td) / "c.pem"
            cert.write_text("not-a-real-cert\n", encoding="utf-8")
            r = subprocess.run(
                [sys.executable, str(ROOT / "scripts/tls_deploy_probe.py"),
                 "--cert", str(cert)],
                capture_output=True, text=True, cwd=str(ROOT),
            )
            self.assertEqual(r.returncode, 2)
            doc = json.loads(r.stdout)
            self.assertFalse(doc["complete"])
            self.assertFalse(doc["ok"])
            self.assertTrue(doc["files"]["cert"]["exists"])


if __name__ == "__main__":
    unittest.main()
