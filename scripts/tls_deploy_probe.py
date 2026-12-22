#!/usr/bin/env python3
"""TLS deployment probe — evidence-oriented, never claims complete alone.

Checks optional env/paths for certificate material and can attempt a
TLS handshake against a URL when ``--url`` is provided. Exit 0 only when
a live handshake succeeds; configuration-file presence alone is NOT
sufficient for ``ok: true`` with ``complete: true``.
"""
from __future__ import annotations

import argparse
import json
import os
import ssl
from pathlib import Path


def probe_files(cert: str | None, key: str | None, ca: str | None) -> dict:
    files = {}
    for label, p in (("cert", cert), ("key", key), ("ca", ca)):
        if not p:
            files[label] = {"configured": False}
            continue
        path = Path(p)
        files[label] = {
            "configured": True,
            "path": str(path),
            "exists": path.is_file(),
            "size_bytes": path.stat().st_size if path.is_file() else None,
        }
    return files


def handshake(url: str, timeout: float = 10.0) -> dict:
    import urllib.request
    if not url.startswith(("https://", "http://")):
        return {"ok": False, "url": url, "error": "scheme must be http or https"}
    ctx = ssl.create_default_context()
    req = urllib.request.Request(url, method="HEAD")  # noqa: S310 — scheme validated below
    try:
        with urllib.request.urlopen(req, context=ctx, timeout=timeout) as resp:  # noqa: S310 # nosec B310 — scheme validated above
            return {
                "ok": True,
                "url": url,
                "status": getattr(resp, "status", None),
                "version": resp.version,
            }
    except Exception as exc:  # noqa: BLE001 — probe must report errors
        return {"ok": False, "url": url, "error": str(exc)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--cert", default=os.environ.get("MERIDIAN_TLS_CERT"))
    ap.add_argument("--key", default=os.environ.get("MERIDIAN_TLS_KEY"))
    ap.add_argument("--ca", default=os.environ.get("MERIDIAN_TLS_CA"))
    ap.add_argument("--url", default=None,
                    help="optional https URL for live handshake")
    ap.add_argument("--timeout", type=float, default=10.0)
    args = ap.parse_args(argv)

    files = probe_files(args.cert, args.key, args.ca)
    files_present = all(
        (not v.get("configured")) or v.get("exists")
        for v in files.values()
    )
    hs = handshake(args.url, timeout=args.timeout) if args.url else None
    complete = bool(hs and hs.get("ok"))
    doc = {
        "ok": complete,
        "complete": complete,
        "files": files,
        "files_present": files_present,
        "handshake": hs,
        "note": (
            "Configuration files alone do not make TLS complete; "
            "pass --url for a live handshake before claiming deployment."
        ),
    }
    print(json.dumps(doc, indent=2, sort_keys=True))
    return 0 if complete else 2


if __name__ == "__main__":
    raise SystemExit(main())
