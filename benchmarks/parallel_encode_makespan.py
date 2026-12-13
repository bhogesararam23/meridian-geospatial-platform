#!/usr/bin/env python3
"""Research makespan estimate for sharded tile encode (not production)."""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.tile.parallel_encode_bench import simulate_encode  # noqa: E402

RESULTS = Path(__file__).resolve().parent / "results"


def main() -> int:
    tiles = [(z, x, y) for z in range(8, 12) for x in range(16) for y in range(16)]
    rows = []
    for shards in (1, 2, 4, 8):
        rows.append(simulate_encode(tiles, shards=shards, workers=shards))
    out = {
        "ok": True,
        "tile_count": len(tiles),
        "rows": rows,
        "note": rows[0]["note"],
        "recorded_at": datetime.now(timezone.utc).isoformat(),
    }
    RESULTS.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    path_out = RESULTS / f"parallel_encode_makespan_{stamp}.json"
    path_out.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "ok": True,
        "wrote": str(path_out),
        "speedups": [r.get("speedup") for r in rows],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
