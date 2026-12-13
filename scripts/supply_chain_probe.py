#!/usr/bin/env python3
"""Supply-chain / dependency audit probe — refuse file-only completeness.

Presence of ``requirements*.txt`` or lockfiles is NOT a completed audit.
Exit 0 only when an actual audit command is run and reports success.
Default mode is dry: print gates and exit 2.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def inventory() -> dict:
    reqs = sorted(p.name for p in ROOT.glob("requirements*.txt"))
    locks = []
    for name in ("Cargo.lock", "go.sum", "package-lock.json", "pnpm-lock.yaml"):
        if (ROOT / name).is_file() or (ROOT / "native/rust/meridian-geo" / name).is_file():
            locks.append(name)
        if (ROOT / "native/go/meridian-acquire" / name).is_file():
            locks.append(f"native/go/meridian-acquire/{name}")
        if (ROOT / "renderer" / name).is_file():
            locks.append(f"renderer/{name}")
    return {
        "requirements_files": reqs,
        "lockfiles_seen": locks,
        "pip_audit_available": shutil.which("pip-audit") is not None,
        "cargo_available": shutil.which("cargo") is not None,
        "note": (
            "Lockfile or requirements presence is not a completed "
            "supply-chain audit"
        ),
    }


def run_pip_audit() -> dict:
    if not shutil.which("pip-audit"):
        return {"ok": False, "error": "pip-audit not installed"}
    proc = subprocess.run(
        ["pip-audit", "-r", str(ROOT / "requirements.txt")],
        capture_output=True, text=True, cwd=str(ROOT),
    )
    return {
        "ok": proc.returncode == 0,
        "returncode": proc.returncode,
        "stdout_tail": (proc.stdout or "")[-2000:],
        "stderr_tail": (proc.stderr or "")[-1000:],
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--run-pip-audit", action="store_true",
                    help="execute pip-audit against requirements.txt")
    args = ap.parse_args()
    inv = inventory()
    audit = run_pip_audit() if args.run_pip_audit else None
    out = {
        "ok": bool(audit and audit.get("ok")),
        "inventory": inv,
        "audit": audit,
        "complete": bool(audit and audit.get("ok")),
        "message": (
            "supply-chain audit complete"
            if audit and audit.get("ok")
            else "NOT complete — inventory only or audit failed; "
                 "pass --run-pip-audit after installing pip-audit"
        ),
    }
    print(json.dumps(out, indent=2, sort_keys=True))
    if out["complete"]:
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
