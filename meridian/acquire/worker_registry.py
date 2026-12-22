"""File-based acquire worker registry (no message bus).

Co-located workers write heartbeat JSON under a shared directory so the
Python scheduler can discover live peers, capabilities, and staleness.
Does **not** authorize datasets and does not introduce Kafka/NATS/gRPC.
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any
from collections.abc import Mapping, Sequence


def _safe_id(worker_id: str) -> str:
    cleaned = "".join(
        c if c.isalnum() or c in "-._" else "_" for c in str(worker_id))
    return (cleaned[:120] or "worker")


class WorkerRegistry:
    """Directory of ``*.worker.json`` heartbeats with TTL expiry."""

    def __init__(self, root: str | Path, *, default_ttl_s: float = 60.0):
        self.root = Path(root)
        self.default_ttl_s = float(default_ttl_s)
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, worker_id: str) -> Path:
        return self.root / f"{_safe_id(worker_id)}.worker.json"

    def register(
            self,
            worker_id: str,
            *,
            capabilities: Sequence[str] | None = None,
            meta: Mapping[str, Any] | None = None,
            ttl_s: float | None = None,
            pid: int | None = None,
    ) -> dict:
        """Create or refresh a worker heartbeat."""
        ttl = self.default_ttl_s if ttl_s is None else float(ttl_s)
        if ttl <= 0:
            raise ValueError("ttl_s must be positive")
        now = time.time()
        doc = {
            "worker_id": str(worker_id),
            "capabilities": sorted(set(str(c) for c in (capabilities or []))),
            "meta": dict(meta or {}),
            "pid": int(pid if pid is not None else os.getpid()),
            "registered_at": now,
            "heartbeat_at": now,
            "expires_at": now + ttl,
            "ttl_s": ttl,
        }
        path = self._path(worker_id)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(json.dumps(doc, sort_keys=True, indent=2) + "\n",
                       encoding="utf-8")
        tmp.replace(path)
        return {"ok": True, "path": str(path), **doc}

    def heartbeat(self, worker_id: str, *, ttl_s: float | None = None) -> dict:
        """Refresh expiry; re-register if missing/corrupt."""
        path = self._path(worker_id)
        doc = None
        if path.is_file():
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    doc = raw
            except (OSError, json.JSONDecodeError):
                doc = None
        caps = list(doc.get("capabilities") or []) if doc else []
        meta = dict(doc.get("meta") or {}) if doc else {}
        return self.register(
            worker_id, capabilities=caps, meta=meta, ttl_s=ttl_s,
            pid=(doc or {}).get("pid"))

    def unregister(self, worker_id: str) -> dict:
        path = self._path(worker_id)
        existed = path.is_file()
        if existed:
            try:
                path.unlink()
            except OSError as e:
                return {"ok": False, "error": str(e), "path": str(path)}
        return {"ok": True, "removed": existed, "path": str(path)}

    def list_workers(self, *, now: float | None = None) -> dict:
        """List live and stale workers without deleting files."""
        t0 = float(now if now is not None else time.time())
        live, stale = [], []
        if self.root.is_dir():
            for p in sorted(self.root.glob("*.worker.json")):
                try:
                    doc = json.loads(p.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    stale.append({
                        "path": str(p), "error": "unreadable", "live": False,
                    })
                    continue
                if not isinstance(doc, Mapping):
                    stale.append({
                        "path": str(p), "error": "invalid", "live": False,
                    })
                    continue
                try:
                    exp = float(doc.get("expires_at") or 0)
                except (TypeError, ValueError):
                    exp = 0.0
                row = {
                    "worker_id": doc.get("worker_id"),
                    "capabilities": list(doc.get("capabilities") or []),
                    "pid": doc.get("pid"),
                    "expires_at": exp,
                    "age_s": round(max(0.0, t0 - float(doc.get("heartbeat_at") or t0)), 3),
                    "path": str(p),
                    "live": exp > t0,
                }
                if row["live"]:
                    live.append(row)
                else:
                    stale.append(row)
        return {
            "ok": True,
            "live_count": len(live),
            "stale_count": len(stale),
            "live": live,
            "stale": stale,
            "path": str(self.root),
            "note": (
                "File-registry discovery only — not consensus; "
                "policy authorization remains Python-side."
            ),
        }

    def purge_stale(self, *, now: float | None = None, dry_run: bool = True) -> dict:
        """Remove expired worker files (default dry-run)."""
        snap = self.list_workers(now=now)
        removed, would = [], []
        for row in snap.get("stale") or []:
            path = row.get("path")
            if not path:
                continue
            would.append(path)
            if dry_run:
                continue
            try:
                Path(path).unlink(missing_ok=True)
                removed.append(path)
            except OSError:
                pass
        return {
            "ok": True,
            "dry_run": dry_run,
            "stale_count": len(would),
            "would_remove": would if dry_run else [],
            "removed": removed,
            "note": "Never deletes live heartbeats",
        }
