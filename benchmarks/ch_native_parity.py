#!/usr/bin/env python3
"""Write machine-readable CH Python↔Rust parity report (research only)."""
from __future__ import annotations

import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from meridian.routing import ch_research as CH  # noqa: E402

RESULTS = ROOT / "benchmarks" / "results"


def _geo_bin() -> Path | None:
    for p in (
        ROOT / "native/rust/meridian-geo/target/release/meridian-geo.exe",
        ROOT / "native/rust/meridian-geo/target/release/meridian-geo",
        ROOT / "native/rust/meridian-geo/target/debug/meridian-geo.exe",
        ROOT / "native/rust/meridian-geo/target/debug/meridian-geo",
    ):
        if p.is_file():
            return p
    return None


def main() -> int:
    adj = [
        [(1, 1.0)],
        [(0, 1.0), (2, 1.0)],
        [(1, 1.0), (3, 1.0)],
        [(2, 1.0)],
    ]
    pairs = [(0, 3), (0, 2), (1, 3), (3, 0)]
    order = [1, 2, 0, 3]
    t0 = time.perf_counter()
    py = CH.parity_report(adj, pairs, order=order)
    py_s = time.perf_counter() - t0
    geo = _geo_bin()
    rust = None
    rust_s = None
    if geo is not None:
        payload = {
            "adj": [[[v, w] for v, w in row] for row in adj],
            "pairs": [list(p) for p in pairs],
            "order": order,
        }
        t1 = time.perf_counter()
        out = subprocess.check_output(
            [str(geo), "ch-parity"],
            input=json.dumps(payload),
            text=True,
        )
        rust_s = time.perf_counter() - t1
        rust = json.loads(out)
    equal = (
        rust is not None
        and rust.get("equal") == py.get("equal")
        and rust.get("incomplete_ch") == py.get("incomplete_ch")
    )
    doc = {
        "ok": bool(py.get("equal") == len(pairs) and (rust is None or equal)),
        "python": {"equal": py.get("equal"), "wall_s": round(py_s, 6)},
        "rust": None if rust is None else {
            "equal": rust.get("equal"),
            "wall_s": round(rust_s or 0, 6),
            "bin": str(geo.relative_to(ROOT)).replace("\\", "/"),
        },
        "cross_lang_equal": equal,
        "note": (
            "Toy undirected CH — research only; not production CH/CRP "
            "and not wired into the router."
        ),
        "ts": datetime.now(timezone.utc).isoformat(),
    }
    RESULTS.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = RESULTS / f"ch_native_parity_{stamp}.json"
    path.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"wrote": str(path.relative_to(ROOT)).replace("\\", "/"),
                      **{k: doc[k] for k in ("ok", "cross_lang_equal", "note")}},
                     indent=2))
    return 0 if doc["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
