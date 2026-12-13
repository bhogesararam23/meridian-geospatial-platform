#!/usr/bin/env python3
"""CI compose host-port guard (#65)."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import check_deploy_host_ports as chk  # noqa: E402


class DeployHostPortGuardTest(unittest.TestCase):
    def test_yaml_flags_unbound_tile_port(self):
        yaml = """
services:
  web:
    ports:
      - "8080:80"
  tile:
    ports:
      - "8787:8787"
"""
        bad = chk.violations_from_compose_yaml(yaml)
        self.assertTrue(any("tile" in m for m in bad), bad)

    def test_yaml_allows_loopback_tile_and_public_web(self):
        yaml = """
services:
  web:
    ports:
      - "8080:80"
  tile:
    ports:
      - "127.0.0.1:8787:8787"
  postgis:
    ports:
      - "127.0.0.1:55433:5432"
"""
        self.assertEqual(chk.violations_from_compose_yaml(yaml), [])

    def test_json_flags_empty_host_ip(self):
        doc = {
            "services": {
                "web": {"ports": [{"published": "8080", "target": 80}]},
                "tile": {
                    "ports": [{
                        "published": "8787",
                        "target": 8787,
                        "host_ip": "",
                    }],
                },
            }
        }
        bad = chk.violations_from_compose_json(doc)
        self.assertTrue(any("tile" in m for m in bad), bad)

    def test_yaml_interpolation_loopback_tile(self):
        yaml = """
services:
  web:
    ports:
      - "${MERIDIAN_WEB_PORT:-8080}:80"
  tile:
    ports:
      - "127.0.0.1:${MERIDIAN_TILE_PORT:-8787}:8787"
"""
        self.assertEqual(chk.violations_from_compose_yaml(yaml), [])

    def test_repo_compose_file_has_no_violations(self):
        text = (ROOT / "docker-compose.deploy.yml").read_text(encoding="utf-8")
        self.assertEqual(chk.violations_from_compose_yaml(text), [])


if __name__ == "__main__":
    unittest.main()
