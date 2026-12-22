#!/usr/bin/env python3
"""Local HTTP Range smoke for a PMTiles file (no deploy port required).

Serves one archive on 127.0.0.1, issues a Range GET for the first 16
bytes, asserts PMTiles magic + 206. Does not activate tilesets.
"""
from __future__ import annotations

import argparse
import http.server
import json
import threading
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT = (
    ROOT / "data/artifacts/tilesets"
    / "b33c8ed02a2275ed028fbe84ba12bd8ce84622d259d737dc6fed9d03f123432c.pmtiles"
)


class _Handler(http.server.BaseHTTPRequestHandler):
    path_file: Path = DEFAULT

    def log_message(self, fmt, *args):  # noqa: A003
        return

    def do_GET(self):  # noqa: N802
        data = self.path_file.read_bytes()
        rng = self.headers.get("Range")
        if rng and rng.startswith("bytes="):
            start_s, _, end_s = rng[6:].partition("-")
            start = int(start_s or 0)
            end = int(end_s) if end_s else len(data) - 1
            end = min(end, len(data) - 1)
            chunk = data[start:end + 1]
            self.send_response(206)
            self.send_header("Content-Range",
                             f"bytes {start}-{end}/{len(data)}")
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(len(chunk)))
            self.send_header("Content-Type", "application/octet-stream")
            self.end_headers()
            self.wfile.write(chunk)
            return
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Content-Type", "application/octet-stream")
        self.end_headers()
        self.wfile.write(data)


def smoke(path: Path, host: str = "127.0.0.1", port: int = 0) -> dict:
    _Handler.path_file = path
    server = http.server.ThreadingHTTPServer((host, port), _Handler)
    port = server.server_address[1]
    th = threading.Thread(target=server.serve_forever, daemon=True)
    th.start()
    try:
        url = f"http://{host}:{port}/archive.pmtiles"
        req = urllib.request.Request(url, headers={"Range": "bytes=0-15"})
        with urllib.request.urlopen(req, timeout=5) as resp:  # noqa: S310 — URL is a localhost server spawned above
            body = resp.read()
            report = {
                "path": str(path),
                "status": resp.status,
                "content_range": resp.headers.get("Content-Range"),
                "body_len": len(body),
                "magic": body[:7].decode("ascii", "replace"),
                "ok": (
                    resp.status == 206
                    and body[:7] == b"PMTiles"
                    and (resp.headers.get("Content-Range") or "").startswith(
                        "bytes 0-15/")
                ),
            }
    finally:
        server.shutdown()
        server.server_close()
    return report


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--path", type=Path, default=DEFAULT)
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()
    if not args.path.is_file():
        print(json.dumps({"ok": False, "error": f"missing {args.path}"}))
        return 2
    report = smoke(args.path)
    text = json.dumps(report, indent=2)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0 if report.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
