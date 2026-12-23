#!/usr/bin/env python3
"""Bootstrap the Campaign 04 integration database (GEO-0014).

Refuses to run unless MERIDIAN_PG_DB contains ``test`` and the host port
is not the pilot (55432). Creates a publishable browser API key and
prints JSON for CI to capture.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _refuse_pilot() -> None:
    db = os.environ.get("MERIDIAN_PG_DB", "")
    port = os.environ.get("MERIDIAN_PG_PORT", "")
    host = os.environ.get("MERIDIAN_PG_HOST", "127.0.0.1")
    if "test" not in db.lower():
        raise SystemExit(
            f"refusing bootstrap: MERIDIAN_PG_DB={db!r} must contain 'test'")
    if port == "55432" or (host in ("127.0.0.1", "localhost") and port == "55432"):
        raise SystemExit("refusing bootstrap: pilot port 55432 is forbidden")


def main() -> int:
    _refuse_pilot()
    from meridian.db import connect, migrate
    from meridian.gateway import auth

    conn = connect()
    try:
        applied = migrate(conn)
        origins = [
            o.strip()
            for o in os.environ.get(
                "MERIDIAN_CORS_ORIGINS",
                "http://127.0.0.1:18080,http://localhost:18080",
            ).split(",")
            if o.strip()
        ]
        key = auth.create_key(
            conn,
            actor="integration-bootstrap",
            label="integration-browser",
            scopes=["map:read", "search:read", "geocode:read",
                    "routing:read", "data:read"],
            environment="dev",
            rate_limit_rpm=6000,
            allowed_origins=origins or None,
            daily_quota=None,
        )
        out = {
            "ok": True,
            "migrations_applied": applied,
            "key_id": key["key_id"],
            "prefix": key["prefix"],
            "api_key": key["api_key"],
            "allowed_origins": key.get("allowed_origins") or origins,
            "fixture_manifest": str(
                ROOT / "fixtures" / "integration" / "manifest.json"),
        }
        print(json.dumps(out, indent=2))
        print(
            "# Set MERIDIAN_BROWSER_API_KEY to api_key and recreate webdist/web",
            file=sys.stderr,
        )
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
