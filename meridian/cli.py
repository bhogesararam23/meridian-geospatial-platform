"""Meridian CLI — offline-capable pipeline commands.

Usage:
    python -m meridian profile <file>...
    python -m meridian archive verify [--root DIR]
    python -m meridian archive put <file> [--root DIR]
    python -m meridian acquire <dataset-id> [--root DIR] [--allow-http]
                                 [--max-bytes N] [--opener urllib|file]
    python -m meridian eligibility [--dataset-id ID]

`acquire` performs a real network fetch unless --opener file is used with a
file:// URL (development only). All commands are safe to run offline except
`acquire` with the default urllib opener.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .acquire.downloader import DownloadError, DownloadTooLarge
from .acquire.engine import DATASETS_DIR, AcquisitionError, acquire, load_card
from .acquire.policy import PolicyDenied, check_eligibility
from .acquire.urlsafety import UrlSafetyError
from .archive.store import ArchiveStore, ArchiveError
from .profiler.profiler import profile_file

DEFAULT_ROOT = Path("data/archive")


def _store(root: str) -> ArchiveStore:
    return ArchiveStore(root)


def cmd_profile(args) -> int:
    rc = 0
    for f in args.files:
        rep = profile_file(f)
        print(json.dumps(rep, indent=2, sort_keys=True))
        if rep.get("confidence") == "none":
            rc = 1
    return rc


def cmd_archive_verify(args) -> int:
    store = _store(args.root)
    rep = store.verify()
    print(json.dumps(rep, indent=2, sort_keys=True))
    return 0 if rep["ok"] else 1


def cmd_archive_put(args) -> int:
    store = _store(args.root)
    rep = store.put_file(args.file, meta={"cli": "archive put"})
    print(json.dumps(rep, indent=2, sort_keys=True))
    return 0


def _file_opener(path_map: dict):
    """Opener that serves local files for file:// URLs (dev/test only).

    Uses urlsafety.validate_url(allow_file=True) so path normalization
    (incl. Windows drive letters) is identical to the safety layer's.
    """
    from .acquire.urlsafety import validate_url

    class _S:
        def __init__(self, fh):
            self._fh = fh
            self.status = 200

        def read(self, n=-1):
            return self._fh.read(n)

        def close(self):
            self._fh.close()

    def opener(url: str, timeout: float):
        info = validate_url(url, allow_file=True)
        p = Path(info["file_path"])
        if not p.is_file():
            raise FileNotFoundError(url)
        return _S(open(p, "rb")), {"Content-Type": "application/octet-stream"}
    return opener


def cmd_acquire(args) -> int:
    store = _store(args.root)
    allow_file = args.opener == "file"
    opener = _file_opener({}) if allow_file else None
    try:
        result = acquire(args.dataset_id, store, allow_http=args.allow_http,
                         allow_file=allow_file, url_override=args.url,
                         max_bytes=args.max_bytes, timeout=args.timeout,
                         opener=opener)
    except PolicyDenied as e:
        print(json.dumps({"denied": True, "dataset_id": e.dataset_id,
                          "reasons": e.reasons}, indent=2))
        return 2
    except (AcquisitionError, ArchiveError, UrlSafetyError, DownloadError,
            DownloadTooLarge, OSError) as e:
        print(json.dumps({"error": str(e)}, indent=2))
        return 1
    print(json.dumps(result["manifest"], indent=2, sort_keys=True))
    return 0


def cmd_eligibility(args) -> int:
    if args.dataset_id:
        cards = [load_card(DATASETS_DIR, args.dataset_id)]
    else:
        cards = [load_card(DATASETS_DIR, p.stem)
                 for p in sorted(DATASETS_DIR.glob("*.json"))]
    out = []
    for c in cards:
        reasons = check_eligibility(c)
        out.append({"dataset_id": c["dataset_id"],
                    "eligible": not reasons, "reasons": reasons})
    print(json.dumps(out, indent=2))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="meridian", description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("profile", help="profile files by content")
    p.add_argument("files", nargs="+")
    p.set_defaults(fn=cmd_profile)

    p = sub.add_parser("archive", help="archive operations")
    asub = p.add_subparsers(dest="sub", required=True)
    pv = asub.add_parser("verify")
    pv.add_argument("--root", default=str(DEFAULT_ROOT))
    pv.set_defaults(fn=cmd_archive_verify)
    pp = asub.add_parser("put")
    pp.add_argument("file")
    pp.add_argument("--root", default=str(DEFAULT_ROOT))
    pp.set_defaults(fn=cmd_archive_put)

    p = sub.add_parser("acquire", help="acquire a registry dataset")
    p.add_argument("dataset_id")
    p.add_argument("--root", default=str(DEFAULT_ROOT))
    p.add_argument("--allow-http", action="store_true")
    p.add_argument("--max-bytes", type=int, default=2 * 1024 ** 3)
    p.add_argument("--timeout", type=float, default=60.0)
    p.add_argument("--opener", choices=["urllib", "file"], default="urllib",
                   help="'file' enables file:// URLs via --url or card entries (offline dev)")
    p.add_argument("--url", default=None,
                   help="override download URL (required for file:// unless card lists one)")
    p.set_defaults(fn=cmd_acquire)

    p = sub.add_parser("eligibility", help="show acquisition eligibility")
    p.add_argument("--dataset-id", default=None)
    p.set_defaults(fn=cmd_eligibility)

    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
