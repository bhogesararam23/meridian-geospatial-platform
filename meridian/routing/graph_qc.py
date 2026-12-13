"""Unified road-graph QC report (directionality + optional native CLIs).

Combines Python directionality completeness with optional Rust
``graph-connectivity`` / ``graph-degrees`` when ``meridian-geo`` and an
``.mrgbin`` path are available. Never invents one-way attributes.
"""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Mapping, Sequence

from .directionality import summarize_edges


def _geo_bin() -> Path | None:
    env = os.environ.get("MERIDIAN_GEO_BIN")
    if env and Path(env).is_file():
        return Path(env)
    root = Path(__file__).resolve().parents[2]
    for p in (
        root / "native/rust/meridian-geo/target/release/meridian-geo.exe",
        root / "native/rust/meridian-geo/target/release/meridian-geo",
        root / "native/rust/meridian-geo/target/debug/meridian-geo.exe",
        root / "native/rust/meridian-geo/target/debug/meridian-geo",
    ):
        if p.is_file():
            return p
    return None


def _run_json(bin_path: Path, args: list[str]) -> dict | None:
    try:
        raw = subprocess.check_output(
            [str(bin_path), *args], text=True, stderr=subprocess.STDOUT)
        return json.loads(raw)
    except (OSError, subprocess.CalledProcessError, json.JSONDecodeError):
        return None


def report_from_edges(edges: Sequence[Mapping], *, source: str | None = None) -> dict:
    """Python-only QC from edge attribute maps."""
    d = summarize_edges(edges, source=source)
    return {
        "ok": True,
        "directionality": d,
        "native": None,
    }


def report_mrgbin(path: str | os.PathLike, *,
                  edges: Sequence[Mapping] | None = None,
                  source: str | None = None) -> dict:
    """QC report for an on-disk MRGBIN01 (+ optional edge attr summary)."""
    p = Path(path)
    out: dict = {
        "ok": p.is_file(),
        "mrgbin": str(p),
        "directionality": summarize_edges(edges or [], source=source)
        if edges is not None else None,
        "native": {},
    }
    if not p.is_file():
        out["error"] = "mrgbin missing"
        return out
    bin_path = _geo_bin()
    if bin_path is None:
        out["native"] = {"skipped": True, "reason": "meridian-geo not built"}
        return out
    und = _run_json(bin_path, ["graph-connectivity", "--graph", str(p)])
    scc = _run_json(
        bin_path, ["graph-connectivity", "--graph", str(p), "--directed"])
    deg = _run_json(bin_path, ["graph-degrees", "--graph", str(p)])
    out["native"] = {
        "undirected": und,
        "scc": scc,
        "degrees": deg,
        "bin": str(bin_path),
    }
    if deg and edges is not None:
        # Cross-check: if all edges unknown/bidirectional in attrs,
        # directed_arcs should equal 2 * edge_count for MRGBIN01.
        d = out["directionality"] or {}
        if d.get("all_unknown") or (
            d.get("counts", {}).get("unknown", 0) + d.get("counts", {}).get("no", 0)
            == d.get("edge_count")
        ):
            out["native"]["bidirectional_arc_check"] = (
                deg.get("directed_arcs") == 2 * deg.get("edges")
            )
    return out
