"""Offline navigation package readiness helpers (research).

Checks whether a caller-supplied artifact bundle has the pieces needed
for offline route + guidance without inventing map data or claiming
production offline apps.
"""
from __future__ import annotations

from pathlib import Path
from collections.abc import Mapping


REQUIRED_KINDS = (
    "mrgbin",
    "mrgpkg",
)


OPTIONAL_KINDS = (
    "mralt",
    "mrgovl",
    "restrictions",
    "nodes",
    "tileset",
    "ch_research",  # toy CH tables — research only, never required
)


def readiness(bundle: Mapping) -> dict:
    """Score offline-nav readiness from a bundle descriptor.

    Expected keys (best-effort): paths or booleans for each kind, plus
    optional ``generation_id`` / ``sha256`` fields. Missing optional
    pieces are reported — never invented.
    """
    if not isinstance(bundle, Mapping):
        raise ValueError("bundle must be a mapping")
    present = {}
    missing_required = []
    for kind in REQUIRED_KINDS:
        val = bundle.get(kind)
        ok = False
        if isinstance(val, bool):
            ok = val
        elif isinstance(val, (str, Path)):
            ok = Path(val).is_file() if str(val) else False
        elif isinstance(val, Mapping):
            ok = bool(val.get("sha256") or val.get("path") or val.get("key"))
        present[kind] = ok
        if not ok:
            missing_required.append(kind)
    optional = {}
    for kind in OPTIONAL_KINDS:
        val = bundle.get(kind)
        if isinstance(val, bool):
            optional[kind] = val
        elif isinstance(val, (str, Path)):
            optional[kind] = Path(val).is_file() if str(val) else False
        elif isinstance(val, Mapping):
            optional[kind] = bool(
                val.get("sha256") or val.get("path") or val.get("key"))
        else:
            optional[kind] = False
    ready = len(missing_required) == 0
    graph_qc = None
    edges = bundle.get("edges")
    nodes = bundle.get("nodes_list") or bundle.get("node_records")
    if isinstance(edges, (list, tuple)):
        from .graph_qc import report_from_edges
        graph_qc = report_from_edges(
            edges,
            nodes=nodes if isinstance(nodes, (list, tuple)) else None,
            source=bundle.get("source"),
            include_soft_mode=False,
            include_uncertainty=False,
        )
        if not graph_qc.get("ok"):
            ready = False
    package_structure = None
    if bundle.get("verify_package_structure"):
        pkg_path = bundle.get("mrgpkg")
        path = None
        if isinstance(pkg_path, (str, Path)) and Path(pkg_path).is_file():
            path = Path(pkg_path)
        elif isinstance(pkg_path, Mapping) and pkg_path.get("path"):
            cand = Path(str(pkg_path["path"]))
            if cand.is_file():
                path = cand
        if path is not None:
            from .package import verify_structure
            package_structure = verify_structure(str(path))
            if not package_structure.get("ok"):
                ready = False
    return {
        "ready": ready,
        "required_present": present,
        "missing_required": missing_required,
        "optional_present": optional,
        "graph_qc": graph_qc,
        "package_structure": package_structure,
        "generation_id": bundle.get("generation_id"),
        "note": (
            "Research readiness only — does not ship an offline app or "
            "invent tiles/graphs. Prefer MRGBIN01 + verified mrgpkg. "
            "Optional edges/node_records fold structural graph QC; "
            "set verify_package_structure=True to fold "
            "package.verify_structure on a file-path mrgpkg."
        ),
    }
