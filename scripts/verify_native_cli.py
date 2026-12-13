#!/usr/bin/env python3
"""Smoke-check native CLIs when release binaries are present."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    report = {"ok": True, "checks": []}
    geo = None
    for p in (
        ROOT / "native/rust/meridian-geo/target/release/meridian-geo.exe",
        ROOT / "native/rust/meridian-geo/target/release/meridian-geo",
    ):
        if p.is_file():
            geo = p
            break
    if geo:
        out = subprocess.check_output([str(geo), "version"], text=True).strip()
        report["checks"].append({"bin": str(geo.relative_to(ROOT)), "version": out, "ok": "meridian-geo" in out})
        if "meridian-geo" not in out:
            report["ok"] = False
        norm = subprocess.check_output(
            [str(geo), "normalize-name", "--text", "Wilmington, DE"],
            text=True,
        )
        n = json.loads(norm)["normalized"]
        report["checks"].append({"normalize": n, "ok": n == "wilmington de"})
        if n != "wilmington de":
            report["ok"] = False
    else:
        report["checks"].append({"bin": "meridian-geo", "skipped": True})

    acquire = None
    for p in (
        ROOT / "native/go/meridian-acquire/meridian-acquire.exe",
        ROOT / "native/go/meridian-acquire/meridian-acquire",
    ):
        if p.is_file():
            acquire = p
            break
    if acquire is None:
        # try go run
        try:
            out = subprocess.check_output(
                ["go", "run", ".", "version"],
                cwd=ROOT / "native/go/meridian-acquire",
                text=True,
            )
            data = json.loads(out)
            report["checks"].append({"bin": "meridian-acquire", "via": "go run", "ok": data.get("ok") is True})
            if not data.get("ok"):
                report["ok"] = False
        except Exception as e:
            report["checks"].append({"bin": "meridian-acquire", "skipped": True, "error": str(e)})
    else:
        try:
            out = subprocess.check_output(
                [str(acquire), "version"], text=True, stderr=subprocess.PIPE)
            data = json.loads(out)
            ops = data.get("ops") or []
            ops_ok = all(op in ops for op in ("publish", "check_url", "hash_file"))
            report["checks"].append({
                "bin": str(acquire.relative_to(ROOT)),
                "ok": data.get("ok") is True and ops_ok,
                "ops": ops,
            })
            if not data.get("ok") or not ops_ok:
                report["ok"] = False
        except (subprocess.CalledProcessError, json.JSONDecodeError) as e:
            report["ok"] = False
            report["checks"].append({
                "bin": str(acquire.relative_to(ROOT)),
                "ok": False,
                "error": str(e),
                "hint": "rebuild with: go build -C native/go/meridian-acquire",
            })

    print(json.dumps(report, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
