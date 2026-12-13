"""Export package turn restrictions as a Rust-compatible JSON sidecar.

Format matches ``meridian-geo`` ``parse_restriction_sidecar``:
``{"restrictions": [[via, in_edge_id, out_edge_id, kind], ...]}``.

Absolute-ban semantics in Rust until bearing-aware classification lands.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def restrictions_from_package_payload(payload: dict[str, Any]) -> list[list]:
    rows = []
    for item in payload.get("restrictions") or []:
        if len(item) < 4:
            continue
        via, ein, eout, kind = item[0], item[1], item[2], item[3]
        rows.append([int(via), int(ein), int(eout), str(kind)])
    return rows


def write_restrictions_sidecar(payload: dict[str, Any], path: Path) -> int:
    """Write sidecar JSON; return number of restriction rows."""
    rows = restrictions_from_package_payload(payload)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"restrictions": rows}, indent=2) + "\n",
        encoding="utf-8",
    )
    return len(rows)
