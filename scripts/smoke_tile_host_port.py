#!/usr/bin/env python3
"""Smoke the deploy tile host port mapping (health + optional tiles list)."""
from __future__ import annotations

import argparse
import json
import urllib.error
import urllib.request


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--base", default="http://127.0.0.1:8787")
    args = p.parse_args()
    report = {"base": args.base, "ok": True, "checks": []}
    for path in ("/health", "/tiles"):
        url = args.base.rstrip("/") + path
        if not url.startswith(("http://", "https://")):
            raise SystemExit(f"refusing non-http(s) URL: {url!r}")
        try:
            with urllib.request.urlopen(url, timeout=5) as resp:  # noqa: S310 # nosec B310 — scheme validated above
                body = resp.read()
                entry = {
                    "path": path,
                    "status": resp.status,
                    "bytes": len(body),
                    "ok": 200 <= resp.status < 300,
                }
                if path == "/health":
                    try:
                        entry["json"] = json.loads(body.decode())
                        entry["ok"] = entry["ok"] and entry["json"].get("ok") is True
                    except json.JSONDecodeError:
                        entry["ok"] = False
                if path == "/tiles":
                    try:
                        data = json.loads(body.decode())
                        entry["tileset_count"] = len(data.get("tilesets") or [])
                    except json.JSONDecodeError:
                        entry["ok"] = False
        except urllib.error.URLError as e:
            entry = {"path": path, "ok": False, "error": str(e)}
        report["checks"].append(entry)
        if not entry.get("ok"):
            report["ok"] = False
    print(json.dumps(report, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
