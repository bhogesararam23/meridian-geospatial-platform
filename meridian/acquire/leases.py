"""Multi-process file leases for acquire workers (no message bus).

Single-process ``--idempo-file`` caches completed ticket results. This
module coordinates **in-progress** work across processes via one lease
file per key under a directory, using ``O_CREAT|O_EXCL`` for exclusive
create and TTL expiry for crash recovery.

Not a distributed consensus system. Suitable for co-located workers
sharing a filesystem. Does not bypass dataset authorization policy.
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any


class LeaseError(RuntimeError):
    """Lease acquire/renew/release failure."""


def _safe_name(key: str) -> str:
    # Keep keys filesystem-safe without inventing collision-prone hashes
    # for short keys; long keys get a truncated hex digest prefix.
    cleaned = "".join(c if c.isalnum() or c in "-._" else "_" for c in key)
    if len(cleaned) > 120:
        import hashlib
        digest = hashlib.sha256(key.encode("utf-8")).hexdigest()[:24]
        cleaned = f"{cleaned[:80]}_{digest}"
    return cleaned or "empty"


class FileLeaseManager:
    """Directory of ``*.lease`` JSON files with exclusive create + TTL."""

    def __init__(self, root: str | Path, *, default_ttl_s: float = 300.0):
        self.root = Path(root)
        self.default_ttl_s = float(default_ttl_s)
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        return self.root / f"{_safe_name(key)}.lease"

    def _read(self, path: Path) -> dict[str, Any] | None:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        if not isinstance(data, dict):
            return None
        return data

    def _expired(self, doc: dict[str, Any], *, now: float | None = None) -> bool:
        now = time.time() if now is None else now
        try:
            return float(doc.get("expires_at", 0)) <= now
        except (TypeError, ValueError):
            return True

    def try_acquire(
            self,
            key: str,
            owner: str,
            *,
            ttl_s: float | None = None,
    ) -> dict[str, Any]:
        """Attempt exclusive lease. Returns status dict (never raises on busy)."""
        ttl = self.default_ttl_s if ttl_s is None else float(ttl_s)
        now = time.time()
        path = self._path(key)
        doc = {
            "key": key,
            "owner": owner,
            "acquired_at": now,
            "expires_at": now + ttl,
            "ttl_s": ttl,
        }
        payload = (json.dumps(doc, sort_keys=True) + "\n").encode("utf-8")
        flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY
        try:
            fd = os.open(str(path), flags, 0o644)
        except FileExistsError:
            existing = self._read(path)
            if existing is not None and self._expired(existing, now=now):
                # Crash recovery: remove expired and retry once.
                try:
                    path.unlink()
                except OSError:
                    return {"ok": False, "status": "busy", "holder": existing}
                try:
                    fd = os.open(str(path), flags, 0o644)
                except FileExistsError:
                    again = self._read(path)
                    return {
                        "ok": False,
                        "status": "busy",
                        "holder": again,
                    }
            else:
                return {
                    "ok": False,
                    "status": "busy",
                    "holder": existing,
                }
        try:
            os.write(fd, payload)
        finally:
            os.close(fd)
        return {"ok": True, "status": "acquired", "lease": doc}

    def renew(
            self,
            key: str,
            owner: str,
            *,
            ttl_s: float | None = None,
    ) -> dict[str, Any]:
        path = self._path(key)
        doc = self._read(path)
        if doc is None:
            return {"ok": False, "status": "missing"}
        if doc.get("owner") != owner:
            return {"ok": False, "status": "not_owner", "holder": doc}
        if self._expired(doc):
            return {"ok": False, "status": "expired", "holder": doc}
        ttl = self.default_ttl_s if ttl_s is None else float(ttl_s)
        now = time.time()
        doc["expires_at"] = now + ttl
        doc["ttl_s"] = ttl
        doc["renewed_at"] = now
        path.write_text(json.dumps(doc, sort_keys=True) + "\n", encoding="utf-8")
        return {"ok": True, "status": "renewed", "lease": doc}

    def release(self, key: str, owner: str) -> dict[str, Any]:
        path = self._path(key)
        doc = self._read(path)
        if doc is None:
            return {"ok": True, "status": "absent"}
        if doc.get("owner") != owner:
            return {"ok": False, "status": "not_owner", "holder": doc}
        try:
            path.unlink()
        except OSError as exc:
            return {"ok": False, "status": "unlink_failed", "error": str(exc)}
        return {"ok": True, "status": "released", "lease": doc}

    def inventory(self, *, now: float | None = None) -> dict[str, Any]:
        """Report live vs expired leases without deleting anything."""
        now = time.time() if now is None else now
        live: list[dict[str, Any]] = []
        expired: list[dict[str, Any]] = []
        corrupt = 0
        for path in sorted(self.root.glob("*.lease")):
            doc = self._read(path)
            if doc is None:
                corrupt += 1
                continue
            row = {
                "file": path.name,
                "key": doc.get("key"),
                "owner": doc.get("owner"),
                "expires_at": doc.get("expires_at"),
                "ttl_s": doc.get("ttl_s"),
                "remaining_s": None,
            }
            try:
                remaining = float(doc.get("expires_at", 0)) - now
                row["remaining_s"] = remaining
            except (TypeError, ValueError):
                remaining = -1.0
                row["remaining_s"] = None
            if remaining <= 0 or self._expired(doc, now=now):
                expired.append(row)
            else:
                live.append(row)
        return {
            "ok": True,
            "live_count": len(live),
            "expired_count": len(expired),
            "corrupt_count": corrupt,
            "live": live,
            "expired": expired,
            "note": "Inventory only — use cleanup_expired to remove stale leases",
        }

    def cleanup_expired(self) -> dict[str, Any]:
        now = time.time()
        removed: list[str] = []
        kept = 0
        for path in sorted(self.root.glob("*.lease")):
            doc = self._read(path)
            if doc is None or self._expired(doc, now=now):
                try:
                    path.unlink()
                    removed.append(path.name)
                except OSError:
                    pass
            else:
                kept += 1
        return {
            "ok": True,
            "removed": removed,
            "removed_count": len(removed),
            "kept": kept,
        }

    def run_with_heartbeat(
            self,
            key: str,
            owner: str,
            fn,
            *,
            ttl_s: float | None = None,
            renew_every_s: float | None = None,
    ) -> dict[str, Any]:
        """Acquire a lease, renew periodically while ``fn`` runs, then release.

        ``fn`` is a zero-arg callable. Heartbeat uses wall-clock checks
        between a single-threaded call — not a background thread — so
        long blocking work inside ``fn`` should renew itself or keep
        chunks short. Returns status + ``fn`` result without bypassing
        dataset authorization policy.
        """
        acq = self.try_acquire(key, owner, ttl_s=ttl_s)
        if not acq.get("ok"):
            return {
                "ok": False,
                "status": acq.get("status"),
                "holder": acq.get("holder"),
                "result": None,
            }
        ttl = self.default_ttl_s if ttl_s is None else float(ttl_s)
        interval = renew_every_s if renew_every_s is not None else max(1.0, ttl / 3.0)
        renewals = 0
        error = None
        result = None
        started = time.time()
        last_renew = started
        try:
            # Cooperative heartbeat: renew before invoking fn and after.
            ren = self.renew(key, owner, ttl_s=ttl)
            if ren.get("ok"):
                renewals += 1
                last_renew = time.time()
            result = fn()
            if time.time() - last_renew >= interval:
                ren = self.renew(key, owner, ttl_s=ttl)
                if ren.get("ok"):
                    renewals += 1
        except Exception as exc:  # noqa: BLE001 — surface to caller
            error = str(exc)
        finally:
            rel = self.release(key, owner)
        return {
            "ok": error is None and bool(rel.get("ok")),
            "status": "completed" if error is None else "failed",
            "renewals": renewals,
            "result": result,
            "error": error,
            "release": rel,
            "elapsed_s": round(time.time() - started, 3),
            "note": (
                "Single-threaded cooperative heartbeat — not a distributed "
                "coordinator; policy authorization remains in Python acquire."
            ),
        }
