#!/usr/bin/env python3
"""Dry checklist for a BUILD 1.3 serving-archive rebuild (no activation).

Does **not** submit tile jobs, touch the pilot DB, or activate tilesets.
Prints the env/safety gates and the exact command shape used for spool13.

Owner must run the rebuild explicitly under pilot PostGIS **55432**,
restore env afterwards, and keep ``skip_activate``.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def checklist() -> dict:
    port = os.environ.get("MERIDIAN_PG_PORT", "")
    db = os.environ.get("MERIDIAN_PG_DB", "")
    return {
        "ok": True,
        "build_version_target": "1.3",
        "activation": "forbidden_in_this_script",
        "current_env": {
            "MERIDIAN_PG_PORT": port or None,
            "MERIDIAN_PG_DB": db or None,
            "pilot_port_expected": "55432",
            "port_looks_pilot": port == "55432",
            "db_looks_test": "test" in db.lower() if db else None,
        },
        "gates": [
            "Pin MERIDIAN_PG_PORT=55432 for pilot PostGIS only",
            "Unset host MERIDIAN_PG_DB when creating deploy tiles if needed",
            "Always skip_activate / leave tileset status built",
            "Restore MERIDIAN_PG_* after the run (test isolation)",
            "Compare PMTiles vs spool13 candidate before any activation talk",
            "Do not retire active tileset",
        ],
        "reference_candidate": {
            "tileset_key": "rel-m5-pilot-01-spool13-webmerc",
            "sha256_prefix": "b33c8ed0",
            "docs": "docs/engineering/SPOOL_BYTE_IDENTITY.md",
            "bench": "benchmarks/build_spool_candidate.py",
        },
        "suggested_commands": [
            "set MERIDIAN_PG_PORT=55432  # PowerShell: $env:MERIDIAN_PG_PORT='55432'",
            "python benchmarks/build_spool_candidate.py  # already skip_activate",
            "python benchmarks/compare_pmtiles_archives.py --decode ...",
            "# restore MERIDIAN_PG_PORT / MERIDIAN_PG_DB after",
        ],
        "do_not": [
            "activate spool13 / spool13r",
            "run destructive tests against pilot",
            "claim serving rebuild complete from this checklist alone",
        ],
    }


def main() -> int:
    doc = checklist()
    print(json.dumps(doc, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
