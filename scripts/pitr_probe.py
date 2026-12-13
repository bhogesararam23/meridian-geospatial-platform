#!/usr/bin/env python3
"""PITR readiness probe — configuration evidence only unless a drill runs.

Inspects optional PostgreSQL recovery settings via env or a provided
``postgresql.conf`` / ``recovery`` snippet. Never claims PITR complete
without ``--drill-evidence`` pointing at a recorded recovery drill log.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path


KEYS = (
    "wal_level",
    "archive_mode",
    "archive_command",
    "restore_command",
    "archive_timeout",
)


def parse_conf(text: str) -> dict:
    out = {}
    for line in text.splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        m = re.match(r"^(\w+)\s*=\s*(.+)$", s)
        if not m:
            continue
        k, v = m.group(1), m.group(2).split("#", 1)[0].strip().strip("'\"")
        if k in KEYS:
            out[k] = v
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--conf", default=os.environ.get("MERIDIAN_PG_CONF"),
                    help="postgresql.conf path (optional)")
    ap.add_argument("--drill-evidence", default=None,
                    help="path to a recorded PITR recovery drill log")
    args = ap.parse_args(argv)

    settings = {}
    conf_exists = False
    if args.conf:
        p = Path(args.conf)
        conf_exists = p.is_file()
        if conf_exists:
            settings = parse_conf(p.read_text(encoding="utf-8", errors="replace"))

    drill = None
    if args.drill_evidence:
        dp = Path(args.drill_evidence)
        drill = {
            "path": str(dp),
            "exists": dp.is_file(),
            "size_bytes": dp.stat().st_size if dp.is_file() else None,
        }

    archive_ok = (
        settings.get("wal_level") in ("replica", "logical")
        and str(settings.get("archive_mode", "")).lower() in ("on", "always")
        and bool(settings.get("archive_command"))
    )
    complete = bool(drill and drill.get("exists") and drill.get("size_bytes", 0) > 0)
    doc = {
        "ok": complete,
        "complete": complete,
        "conf_exists": conf_exists,
        "settings": settings,
        "archive_config_looks_enabled": archive_ok,
        "drill": drill,
        "note": (
            "Configuration files alone do not make PITR complete; "
            "provide --drill-evidence from an actual recovery drill."
        ),
    }
    print(json.dumps(doc, indent=2, sort_keys=True))
    return 0 if complete else 2


if __name__ == "__main__":
    raise SystemExit(main())
