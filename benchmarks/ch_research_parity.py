#!/usr/bin/env python3
"""Toy CH witness-parity harness (research; not production CH)."""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing import ch_research as CH  # noqa: E402

RESULTS = Path(__file__).resolve().parent / "results"


def main() -> int:
    # Path graph + triangle — documented research fixtures only.
    path = [
        [(1, 1.0)],
        [(0, 1.0), (2, 1.0)],
        [(1, 1.0), (3, 1.0)],
        [(2, 1.0)],
    ]
    tri = [
        [(1, 1.0), (2, 1.5)],
        [(0, 1.0), (2, 1.0)],
        [(0, 1.5), (1, 1.0)],
    ]
    path_rep = CH.parity_report(path, [(0, 3), (0, 2), (1, 3)], order=[1, 2, 0, 3])
    tri_rep = CH.parity_report(tri, [(0, 2), (1, 0), (2, 1)])
    out = {
        "ok": path_rep["equal"] == path_rep["pairs"]
        and tri_rep["equal"] == tri_rep["pairs"],
        "path": path_rep,
        "triangle": tri_rep,
        "note": path_rep["note"],
        "recorded_at": datetime.now(timezone.utc).isoformat(),
    }
    RESULTS.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    path_out = RESULTS / f"ch_research_parity_{stamp}.json"
    path_out.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": out["ok"], "wrote": str(path_out)}, indent=2))
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
