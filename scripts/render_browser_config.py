#!/usr/bin/env python3
"""Render runtime ``config.js`` for the web map (GEO-0010 / #20).

JSON-encodes ``MERIDIAN_PUBLIC_API_URL`` and ``MERIDIAN_BROWSER_API_KEY`` so
quotes, backslashes, and percent signs in env values cannot break JavaScript
or inject script into the page origin.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path


def render_config_js(
    api_url: str | None = None,
    api_key: str | None = None,
) -> str:
    cfg = {
        "apiUrl": api_url if api_url is not None else os.environ.get("MERIDIAN_PUBLIC_API_URL", ""),
        "apiKey": api_key if api_key is not None else os.environ.get("MERIDIAN_BROWSER_API_KEY", ""),
    }
    return "window.MERIDIAN_CONFIG=" + json.dumps(cfg, ensure_ascii=False) + ";\n"


def main(argv: list[str] | None = None) -> int:
    out = Path(os.environ.get("MERIDIAN_CONFIG_OUT", "config.js"))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_config_js(), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())