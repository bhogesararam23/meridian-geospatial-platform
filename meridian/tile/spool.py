"""Disk spool for tile features so a partition does not retain every
prepared geometry at once.

Each tile is a newline-delimited JSON file. Encoding reads one tile,
then deletes it. Open file handles are capped; closed files are
reopened for append.
"""
from __future__ import annotations

import json
import os
import shutil
import tempfile


def parse_spool_filename(name: str) -> tuple[int, int, int] | None:
    """Parse ``z_x_y.ndjson`` → (z, x, y); None if not a spool tile file."""
    if not name.endswith(".ndjson"):
        return None
    stem = name[:-7]
    parts = stem.split("_")
    if len(parts) != 3:
        return None
    try:
        return int(parts[0]), int(parts[1]), int(parts[2])
    except ValueError:
        return None


class TileSpool:
    def __init__(self, max_open: int = 64, *, dir: str | None = None):
        """Create a spool. Pass ``dir`` to resume an interrupted build."""
        if dir is None:
            self.dir = tempfile.mkdtemp(prefix="mr-tilespool-")
            self._owned = True
        else:
            self.dir = dir
            os.makedirs(self.dir, exist_ok=True)
            self._owned = False
        self.max_open = max_open
        self._open: dict[tuple, object] = {}
        self.paths: dict[tuple, str] = {}
        if not self._owned:
            self._reindex()

    def _reindex(self) -> None:
        for name in os.listdir(self.dir):
            key = parse_spool_filename(name)
            if key is None:
                continue
            self.paths[key] = os.path.join(self.dir, name)

    def pending_tiles(self) -> list[tuple[int, int, int]]:
        """Sorted z/x/y keys present on disk (for interrupted-build recovery)."""
        return sorted(self.paths)

    def recovery_report(self) -> dict:
        """Summarize resumed spool state without inventing missing tiles."""
        pending = self.pending_tiles()
        by_z: dict[int, int] = {}
        bytes_total = 0
        for z, x, y in pending:
            by_z[z] = by_z.get(z, 0) + 1
            path = self.paths.get((z, x, y))
            if path and os.path.isfile(path):
                bytes_total += os.path.getsize(path)
        return {
            "dir": self.dir,
            "pending_count": len(pending),
            "by_zoom": dict(sorted(by_z.items())),
            "bytes_on_disk": bytes_total,
            "owned_temp": self._owned,
            "note": (
                "pending_count is tiles already spooled — not the full "
                "planned set; callers must compare against the job plan"
            ),
        }

    def add(self, z: int, x: int, y: int, feature: dict) -> None:
        key = (z, x, y)
        fh = self._open.get(key)
        if fh is None:
            path = self.paths.get(key)
            if path is None:
                path = os.path.join(
                    self.dir, f"{z}_{x}_{y}.ndjson")
                self.paths[key] = path
            if len(self._open) >= self.max_open:
                self._close_one()
            fh = open(path, "a", encoding="utf-8", newline="\n")
            self._open[key] = fh
        line = {k: v for k, v in feature.items() if not str(k).startswith("_")}
        line["_layer"] = feature.get("_layer")
        fh.write(json.dumps(line, sort_keys=True, separators=(",", ":"),
                            default=str))
        fh.write("\n")

    def tiles(self):
        self.close()
        for key in sorted(self.paths):
            path = self.paths[key]
            feats = []
            with open(path, encoding="utf-8") as fh:
                for line in fh:
                    if line.strip():
                        feats.append(json.loads(line))
            yield key, feats
            os.unlink(path)

    def close(self) -> None:
        for fh in self._open.values():
            fh.close()
        self._open.clear()

    def cleanup(self) -> None:
        self.close()
        if self._owned:
            shutil.rmtree(self.dir, ignore_errors=True)

    def _close_one(self) -> None:
        key = next(iter(self._open))
        self._open.pop(key).close()
