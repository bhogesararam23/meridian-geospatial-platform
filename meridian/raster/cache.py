"""Bounded on-disk tile cache for the raster tile server (GEO-0009 §8,
GEO-0010 M-workstream M groundwork).

Design:
- Content-addressed filenames: sha256 of the full render key.
- Bounded by total bytes (LRU eviction by file mtime).
- Corruption detection: PNG magic + nonzero size verified on read;
  bad entries are deleted and recomputed.
- Per-key locks bound concurrent duplicate work for the same tile.
- Metrics: hits/misses/stores/evictions/errors exposed for /health.

Config (env):
  MERIDIAN_RASTER_CACHE_DIR   default ./data/cache/raster-tiles
  MERIDIAN_RASTER_CACHE_MAX_MB default 512
  MERIDIAN_RASTER_CACHE=0     disables the cache entirely
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from pathlib import Path

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
WEBP_MAGIC = b"RIFF"
_VALID_MAGICS = (PNG_MAGIC, WEBP_MAGIC)


def render_key(ts: dict, z: int, x: int, y: int, fmt: str) -> str:
    """Immutable cache key covering every input that changes output:
    tileset identity, generation, tile coords, format, and the full
    serving config (bands/resampling/tile_size/colormap)."""
    cfg = ts.get("config") or {}
    payload = {
        "asset": ts.get("asset_id"),
        "sha": ts.get("cog_sha256"),
        "gen": ts.get("generation"),
        "key": ts.get("tileset_key"),
        "z": z, "x": x, "y": y, "fmt": fmt,
        "cfg": {k: cfg.get(k) for k in
                ("bands", "resampling", "tile_size", "colormap",
                 "format")},
    }
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, default=str).encode()
    ).hexdigest()


class TileCache:
    def __init__(self, root: str | Path | None = None,
                 max_bytes: int | None = None):
        env_dir = os.environ.get("MERIDIAN_RASTER_CACHE_DIR")
        self.root = Path(root or env_dir or "data/cache/raster-tiles")
        env_mb = os.environ.get("MERIDIAN_RASTER_CACHE_MAX_MB")
        if max_bytes is not None:
            self.max_bytes = int(max_bytes)          # already bytes
        else:
            self.max_bytes = int(env_mb or 512) * 1024 * 1024  # MB -> bytes
        self._locks: dict[str, threading.Lock] = {}
        self._locks_guard = threading.Lock()
        self._metrics = {"hits": 0, "misses": 0, "stores": 0,
                         "evictions": 0, "corrupt": 0, "errors": 0,
                         "bytes": 0}
        self.enabled = os.environ.get("MERIDIAN_RASTER_CACHE", "1") != "0"
        if self.enabled:
            self.root.mkdir(parents=True, exist_ok=True)
            for stale in self.root.rglob("*.tmp"):   # crashed writes
                try:
                    stale.unlink()
                except OSError:
                    pass
            self._metrics["bytes"] = self._dir_size()

    # ---------------- internals ----------------

    def _path(self, key: str) -> Path:
        return self.root / key[:2] / f"{key}.png"

    def _dir_size(self) -> int:
        total = 0
        for p in self.root.rglob("*.png"):
            try:
                total += p.stat().st_size
            except OSError:
                pass
        return total

    def _lock_for(self, key: str) -> threading.Lock:
        with self._locks_guard:
            lk = self._locks.get(key)
            if lk is None:
                lk = self._locks[key] = threading.Lock()
            return lk

    def _evict_if_needed(self) -> None:
        if self._metrics["bytes"] <= self.max_bytes:
            return
        files = []
        for p in self.root.rglob("*.png"):
            try:
                st = p.stat()
                files.append((st.st_mtime, st.st_size, p))
            except OSError:
                continue
        files.sort()  # oldest first
        for _, size, p in files:
            if self._metrics["bytes"] <= self.max_bytes:
                break
            try:
                p.unlink()
                self._metrics["bytes"] -= size
                self._metrics["evictions"] += 1
            except OSError:
                pass

    # ---------------- public ----------------

    def _fetch(self, key: str) -> tuple[str, bytes | None]:
        """Raw read -> ("hit", data) | ("miss", None) | ("corrupt", None).
        No metrics — callers decide how to count."""
        p = self._path(key)
        try:
            if not p.is_file():
                return "miss", None
            data = p.read_bytes()
            if not data.startswith(_VALID_MAGICS) or len(data) < 33:
                try:
                    p.unlink()
                except OSError:
                    pass
                return "corrupt", None
            os.utime(p, None)      # refresh LRU mtime
            return "hit", data
        except OSError:
            return "miss", None

    def get(self, key: str) -> bytes | None:
        if not self.enabled:
            return None
        status, data = self._fetch(key)
        if status == "hit":
            self._metrics["hits"] += 1
        else:
            if status == "corrupt":
                self._metrics["corrupt"] += 1
            self._metrics["misses"] += 1
        return data

    def put(self, key: str, data: bytes) -> None:
        if not self.enabled:
            return
        try:
            p = self._path(key)
            p.parent.mkdir(parents=True, exist_ok=True)
            tmp = p.with_suffix(".tmp")
            tmp.write_bytes(data)
            tmp.replace(p)          # atomic on same filesystem
            self._metrics["bytes"] += len(data)
            self._metrics["stores"] += 1
            self._evict_if_needed()
        except OSError:
            self._metrics["errors"] += 1

    def get_or_render(self, key: str, render) -> bytes:
        """Return cached bytes or call render() once per key.
        ``render`` must return PNG bytes."""
        cached = self.get(key)
        if cached is not None:
            return cached
        lk = self._lock_for(key)
        with lk:
            status, cached = self._fetch(key)   # re-check, no double count
            if status == "hit":
                self._metrics["hits"] += 1
                return cached
            if status == "corrupt":
                self._metrics["corrupt"] += 1
            data = render()
            self.put(key, data)
            return data

    def stats(self) -> dict:
        return {**self._metrics,
                "enabled": self.enabled,
                "max_bytes": self.max_bytes,
                "dir": str(self.root)}


_cache: TileCache | None = None
_cache_lock = threading.Lock()


def get_cache() -> TileCache:
    global _cache
    with _cache_lock:
        if _cache is None:
            _cache = TileCache()
        return _cache
