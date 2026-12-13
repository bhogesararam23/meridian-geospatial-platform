#!/usr/bin/env python3
"""Local CAS operator smoke: put → has → stat → list → inventory →
read-range → integrity-audit → purge-tmp.

Uses a temporary archive root. Optional Go parity when MERIDIAN_ACQUIRE_BIN
is set. Does not touch production archives.
"""
from __future__ import annotations

import io
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.archive.store import ArchiveStore  # noqa: E402


def main() -> int:
    report = {"ok": True, "checks": []}
    with tempfile.TemporaryDirectory() as td:
        store = ArchiveStore(Path(td) / "archive")
        put = store.put_stream(io.BytesIO(b"cas-ops-smoke"), meta={"t": 1})
        sha = put["sha256"]
        report["checks"].append({"put": True, "sha256": sha})

        has = store.has(sha)
        report["checks"].append({"has": has, "ok": has})
        if not has:
            report["ok"] = False

        st = store.stat(sha)
        report["checks"].append({"stat_ok": st.get("ok"), "size": st.get("size_bytes")})

        listing = store.list_blobs()
        report["checks"].append({"list_count": listing.get("blob_count")})

        inv = store.inventory()
        report["checks"].append({
            "inventory_ok": inv.get("ok"),
            "tmp_leftover_count": inv.get("tmp_leftover_count"),
        })

        rng = store.read_range(sha, offset=0, length=4)
        report["checks"].append({
            "read_range_ok": rng.get("ok") and rng.get("data") == b"cas-",
            "ok": rng.get("ok") and rng.get("data") == b"cas-",
        })
        if not (rng.get("ok") and rng.get("data") == b"cas-"):
            report["ok"] = False

        audit = store.integrity_audit(sample_limit=8)
        report["checks"].append({
            "integrity_audit_ok": audit.get("ok"),
            "ok": audit.get("ok"),
        })
        if not audit.get("ok"):
            report["ok"] = False

        junk = Path(put["path"]).parent / "zzzz.tmp-smoke"
        junk.write_bytes(b"leftover")
        purged = store.purge_tmp(dry_run=False)
        report["checks"].append({
            "purge_removed": purged.get("tmp_removed"),
            "junk_gone": not junk.exists(),
            "ok": purged.get("tmp_removed") == 1 and not junk.exists(),
        })
        if purged.get("tmp_removed") != 1 or junk.exists():
            report["ok"] = False

        go_bin = os.environ.get("MERIDIAN_ACQUIRE_BIN")
        if go_bin and Path(go_bin).is_file():
            from meridian.acquire import go_worker
            go_has = go_worker.has_blob(archive_root=str(store.root), expected_sha=sha)
            report["checks"].append({"go_has": go_has.get("exists"), "ok": go_has.get("exists")})
            if not go_has.get("exists"):
                report["ok"] = False

    print(json.dumps(report, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
