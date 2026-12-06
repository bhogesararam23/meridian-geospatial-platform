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


class TileSpool:
    def __init__(self, max_open: int = 64):
        self.dir = tempfile.mkdtemp(prefix="mr-tilespool-")
        self.max_open = max_open
        self._open: dict[tuple, object] = {}
        self.paths: dict[tuple, str] = {}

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
        shutil.rmtree(self.dir, ignore_errors=True)

    def _close_one(self) -> None:
        key = next(iter(self._open))
        self._open.pop(key).close()
