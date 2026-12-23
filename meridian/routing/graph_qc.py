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
from collections.abc import Mapping, Sequence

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
        raw = subprocess.check_output(  # noqa: S603 — argv list, no shell; binary resolved from repo target dirs
            [str(bin_path), *args], text=True, stderr=subprocess.STDOUT)
        return json.loads(raw)
    except (OSError, subprocess.CalledProcessError, json.JSONDecodeError):
        return None


def validate_edge_records(edges: Sequence[Mapping]) -> dict:
    """Structural QC: duplicates, empty/invalid geometry, bad oneway.

    Does not invent directionality. Reports issue counts and sample ids.
    """
    from .directionality import normalize_oneway

    n = len(edges)
    empty_geom = 0
    short_geom = 0
    nonfinite_len = 0
    nonfinite_coords = 0
    out_of_range_coords = 0
    bad_oneway = 0
    duplicate_keys = 0
    self_loops = 0
    seen: dict[tuple, int] = {}
    samples: dict[str, list] = {
        "empty_geom": [], "short_geom": [], "nonfinite_len": [],
        "nonfinite_coords": [], "out_of_range_coords": [],
        "bad_oneway": [], "duplicate": [], "self_loop": [],
    }

    def _sample(kind: str, eid) -> None:
        if len(samples[kind]) < 5:
            samples[kind].append(eid)

    for i, e in enumerate(edges):
        if not isinstance(e, Mapping):
            bad_oneway += 1
            _sample("bad_oneway", i)
            continue
        eid = e.get("edge_id", e.get("id", i))
        coords = e.get("coords")
        if coords is None:
            empty_geom += 1
            _sample("empty_geom", eid)
        elif not isinstance(coords, (list, tuple)) or len(coords) < 2:
            short_geom += 1
            _sample("short_geom", eid)
        else:
            geom_issues = _coord_issues(coords)
            if geom_issues.get("nonfinite"):
                nonfinite_coords += 1
                _sample("nonfinite_coords", eid)
            if geom_issues.get("out_of_range"):
                out_of_range_coords += 1
                _sample("out_of_range_coords", eid)
        length = e.get("length_m", e.get("length"))
        if length is not None:
            try:
                lf = float(length)
                if not (lf == lf) or lf < 0:  # NaN or negative
                    nonfinite_len += 1
                    _sample("nonfinite_len", eid)
            except (TypeError, ValueError):
                nonfinite_len += 1
                _sample("nonfinite_len", eid)
        raw_ow = e.get("oneway", "unknown")
        try:
            normalize_oneway(raw_ow)
        except Exception:
            bad_oneway += 1
            _sample("bad_oneway", eid)
        # Duplicate undirected endpoint key when from/to present
        a, b = e.get("from_node"), e.get("to_node")
        if a is not None and b is not None:
            if a == b:
                self_loops += 1
                _sample("self_loop", eid)
            key = (min(a, b), max(a, b), str(normalize_oneway(raw_ow)))
            if key in seen:
                duplicate_keys += 1
                _sample("duplicate", eid)
            else:
                seen[key] = eid

    issues = (
        empty_geom + short_geom + nonfinite_len + nonfinite_coords
        + out_of_range_coords + bad_oneway + duplicate_keys + self_loops
    )
    return {
        "ok": issues == 0,
        "edge_count": n,
        "empty_geom": empty_geom,
        "short_geom": short_geom,
        "nonfinite_length": nonfinite_len,
        "nonfinite_coords": nonfinite_coords,
        "out_of_range_coords": out_of_range_coords,
        "bad_oneway": bad_oneway,
        "duplicate_undirected_keys": duplicate_keys,
        "self_loops": self_loops,
        "issue_count": issues,
        "samples": samples,
        "note": (
            "WGS84 lon/lat expected in coords; out_of_range is |lon|>180 "
            "or |lat|>90 — does not invent repaired geometry."
        ),
    }


def _coord_issues(coords) -> dict:
    """Flag non-finite or out-of-range lon/lat vertices (WGS84 assumption)."""
    nonfinite = False
    out_of_range = False
    for pt in coords:
        if not isinstance(pt, (list, tuple)) or len(pt) < 2:
            nonfinite = True
            continue
        try:
            lon = float(pt[0])
            lat = float(pt[1])
        except (TypeError, ValueError):
            nonfinite = True
            continue
        if lon != lon or lat != lat:  # NaN
            nonfinite = True
        elif abs(lon) == float("inf") or abs(lat) == float("inf"):
            nonfinite = True
        if abs(lon) > 180.0 or abs(lat) > 90.0:
            out_of_range = True
    return {"nonfinite": nonfinite, "out_of_range": out_of_range}


def dangling_endpoint_report(
        edges: Sequence[Mapping],
        nodes: Sequence[Mapping] | None = None,
) -> dict:
    """Detect edges whose endpoints are missing from the node set.

    When ``nodes`` is omitted, only self-loops and missing endpoint fields
    are reported (no invented node inventory). Does not invent geometry.
    """
    node_ids: set | None = None
    if nodes is not None:
        node_ids = set()
        for n in nodes:
            if not isinstance(n, Mapping):
                continue
            nid = n.get("node_id", n.get("id"))
            if nid is not None:
                node_ids.add(nid)

    missing_endpoint = 0
    self_loops = 0
    dangling_from = 0
    dangling_to = 0
    samples: dict[str, list] = {
        "missing_endpoint": [],
        "self_loop": [],
        "dangling_from": [],
        "dangling_to": [],
    }

    def _sample(kind: str, eid) -> None:
        if len(samples[kind]) < 5:
            samples[kind].append(eid)

    for i, e in enumerate(edges):
        if not isinstance(e, Mapping):
            missing_endpoint += 1
            _sample("missing_endpoint", i)
            continue
        eid = e.get("edge_id", e.get("id", i))
        a, b = e.get("from_node"), e.get("to_node")
        if a is None or b is None:
            missing_endpoint += 1
            _sample("missing_endpoint", eid)
            continue
        if a == b:
            self_loops += 1
            _sample("self_loop", eid)
        if node_ids is not None:
            if a not in node_ids:
                dangling_from += 1
                _sample("dangling_from", eid)
            if b not in node_ids:
                dangling_to += 1
                _sample("dangling_to", eid)

    orphan_nodes = 0
    if node_ids is not None:
        referenced: set = set()
        for e in edges:
            if not isinstance(e, Mapping):
                continue
            a, b = e.get("from_node"), e.get("to_node")
            if a is not None:
                referenced.add(a)
            if b is not None:
                referenced.add(b)
        orphan_nodes = len(node_ids - referenced)

    # Without a node inventory, missing endpoints are informational only —
    # attribute-only packages (TIGER oneway summaries) omit from/to.
    if node_ids is None:
        issues = self_loops
    else:
        issues = (
            missing_endpoint + self_loops + dangling_from + dangling_to
            + orphan_nodes
        )
    return {
        "ok": issues == 0,
        "edge_count": len(edges),
        "node_count": len(node_ids) if node_ids is not None else None,
        "missing_endpoint": missing_endpoint,
        "self_loops": self_loops,
        "dangling_from": dangling_from,
        "dangling_to": dangling_to,
        "orphan_nodes": orphan_nodes,
        "issue_count": issues,
        "samples": samples,
        "note": (
            "Structural dangling/orphan check — does not invent nodes or "
            "reinterpret oneway. Missing endpoints affect ok only when a "
            "node list is supplied."
        ),
    }


def connectivity_from_edges(edges: Sequence[Mapping]) -> dict:
    """Undirected union-find connectivity over from/to node ids.

    Edges missing endpoints are skipped (counted). Used when mrgbin/native
    CLIs are unavailable. Does not interpret oneway.
    """
    parent: dict = {}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    skipped = 0
    used = 0
    for e in edges:
        if not isinstance(e, Mapping):
            skipped += 1
            continue
        a, b = e.get("from_node"), e.get("to_node")
        if a is None or b is None:
            skipped += 1
            continue
        for n in (a, b):
            if n not in parent:
                parent[n] = n
        union(a, b)
        used += 1
    comps: dict = {}
    for n in parent:
        r = find(n)
        comps[r] = comps.get(r, 0) + 1
    sizes = sorted(comps.values(), reverse=True)
    n_nodes = len(parent)
    largest = sizes[0] if sizes else 0
    return {
        "ok": True,
        "directed": False,
        "nodes": n_nodes,
        "edges_used": used,
        "edges_skipped": skipped,
        "components": len(sizes),
        "largest_component_nodes": largest,
        "largest_ppm": int(largest * 1_000_000 / n_nodes) if n_nodes else 0,
        "isolates": sum(1 for s in sizes if s == 1),
    }


def report_from_edges(edges: Sequence[Mapping], *,
                      source: str | None = None,
                      restrictions: Sequence[Mapping] | None = None,
                      nodes: Sequence[Mapping] | None = None,
                      include_soft_mode: bool = True,
                      include_uncertainty: bool = True) -> dict:
    """Python-only QC from edge attribute maps (+ optional restrictions/nodes)."""
    d = summarize_edges(edges, source=source)
    v = validate_edge_records(edges)
    c = connectivity_from_edges(edges)
    dang = dangling_endpoint_report(edges, nodes)
    t = None
    if restrictions is not None:
        from .turn_qc import validate_restrictions
        edge_ids = []
        node_ids = []
        for e in edges:
            if not isinstance(e, Mapping):
                continue
            eid = e.get("edge_id", e.get("id"))
            if eid is not None:
                edge_ids.append(eid)
            for k in ("from_node", "to_node"):
                if e.get(k) is not None:
                    node_ids.append(e[k])
        t = validate_restrictions(
            restrictions, edge_ids=edge_ids or None, node_ids=node_ids or None)
    part = None
    if nodes is not None:
        from .partition import partition_report
        part = partition_report(nodes, edges)
    soft = None
    access = None
    speed = None
    soft_gate = None
    mode_profiles = None
    multimodal_gate = None
    if include_soft_mode:
        from .soft_mode_inventory import inventory_edge_fields
        from .access_inventory import (
            inventory_edge_access,
            soft_mode_readiness,
        )
        from .speed_profile_inventory import inventory_speed_profiles
        from .soft_mode_gate import evaluate_soft_mode_gate
        soft = inventory_edge_fields(edges)
        access_inv = inventory_edge_access(edges)
        access = {
            **access_inv,
            "readiness": soft_mode_readiness(access_inv),
        }
        speed = inventory_speed_profiles(edges)
        soft_gate = evaluate_soft_mode_gate(edges)
        from .mode_profile_inventory import inventory_mode_profiles
        from .multimodal_gate import evaluate_multimodal_gate
        mode_profiles = inventory_mode_profiles(include_soft=True)
        multimodal_gate = evaluate_multimodal_gate(edges)
    unc = None
    if include_uncertainty:
        from .uncertainty import summarize_uncertainty
        unc = summarize_uncertainty(edges)
    from .directionality import admission_rules, assert_admission_safe
    admission = assert_admission_safe(edges, source=source)
    ok = (
        bool(v.get("ok"))
        and bool(dang.get("ok"))
        and (t is None or bool(t.get("ok")))
        and bool(admission.get("ok"))
    )
    return {
        "ok": ok,
        "directionality": d,
        "structure": v,
        "connectivity": c,
        "dangling": dang,
        "turn_restrictions": t,
        "partition": part,
        "soft_mode": soft,
        "access": access,
        "speed_profiles": speed,
        "soft_mode_gate": soft_gate,
        "mode_profiles": mode_profiles,
        "multimodal_gate": multimodal_gate,
        "uncertainty": unc,
        "admission": {
            **admission,
            "policy": admission_rules(),
        },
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
