#!/usr/bin/env python3
"""Export the gateway OpenAPI spec to docs/api/openapi.json.

The spec is generated from the live FastAPI app — proxied data
families (tiles/search/geocode/autocomplete/routing/raster) appear as
schema stand-ins; the access-control middleware serves them inline.
Regenerate after changing gateway routes:

    python scripts/export_openapi.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.gateway.server import app  # noqa: E402

OUT = ROOT / "docs" / "api" / "openapi.json"


def main() -> int:
    spec = app.openapi()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(spec, indent=2, sort_keys=True) + "\n",
                   encoding="utf-8")
    print(f"wrote {OUT} ({len(spec['paths'])} paths)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
