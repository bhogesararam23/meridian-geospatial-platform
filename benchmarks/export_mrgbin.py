#!/usr/bin/env python3
"""Export a routing package to MRGBIN01 for Rust edge-route-bin."""
from __future__ import annotations

import argparse
import os
import struct
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAGIC = b"MRGBIN01"
DEFAULT_PKG = (
    ROOT / "data/artifacts/routing/graph"
    / "93074ba3c727d46937b0e991b89449a257036ccd1785f9b78bcb365ee1183029.mrgpkg.json.gz"
)


def _oneway_u8(ow: str) -> int:
    from meridian.routing.directionality import mrgbin_oneway_u8
    return mrgbin_oneway_u8(ow)


def _edge_id_u64(raw) -> int:
    try:
        return int(raw) & 0xFFFFFFFFFFFFFFFF
    except (TypeError, ValueError):
        return abs(hash(str(raw))) & 0xFFFFFFFFFFFFFFFF


def export(pkg_path: Path, out_path: Path) -> dict:
    from meridian.routing import package

    t0 = time.perf_counter()
    meta, topo, restr = package.load(str(pkg_path))
    load_s = time.perf_counter() - t0
    node_ids = [n[0] for n in topo["nodes"]]
    id_to = {nid: i for i, nid in enumerate(node_ids)}
    edges = topo["edges"]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    t1 = time.perf_counter()
    with open(out_path, "wb") as f:
        f.write(MAGIC)
        f.write(struct.pack("<II", len(node_ids), len(edges)))
        for e in edges:
            rc = (e.get("road_class") or "S1400").encode("ascii", "ignore")[:8]
            rc = rc + b"\0" * (8 - len(rc))
            ms = e.get("maxspeed_kmh")
            ms_f = float("nan") if ms is None else float(ms)
            f.write(struct.pack(
                "<QII d Bxxx 8s d",
                _edge_id_u64(e["edge_id"]),
                id_to[e["from_node"]],
                id_to[e["to_node"]],
                float(e["length_m"]),
                _oneway_u8(e.get("oneway") or "unknown"),
                rc,
                ms_f,
            ))
    write_s = time.perf_counter() - t1
    size = out_path.stat().st_size
    # Sidecar for Rust --restrictions (via remapped to dense node index).
    from meridian.routing.restrictions_sidecar import write_restrictions_sidecar

    rows = []
    for (via, ein, eout), kinds in (restr or {}).items():
        via_i = id_to.get(via)
        if via_i is None:
            continue
        for kind in kinds:
            rows.append([via_i, int(ein), int(eout), str(kind)])
    side = out_path.with_suffix(out_path.suffix + ".restrictions.json")
    # write helper expects package-shaped payload
    n_restr = write_restrictions_sidecar({"restrictions": rows}, side)
    # Dense node lon/lat sidecar for bearing-aware Rust restrictions.
    import json as _json
    node_coords = []
    for n in topo["nodes"]:
        # package.load topo nodes: (node_id, (lon, lat))
        if (isinstance(n, (list, tuple)) and len(n) == 2
                and isinstance(n[1], (list, tuple)) and len(n[1]) >= 2):
            node_coords.append([float(n[1][0]), float(n[1][1])])
        elif isinstance(n, (list, tuple)) and len(n) >= 3:
            node_coords.append([float(n[1]), float(n[2])])
        elif isinstance(n, dict):
            node_coords.append([float(n["lon"]), float(n["lat"])])
        else:
            raise ValueError(f"unexpected node record: {type(n)!r} {n!r}")
    nodes_side = out_path.with_suffix(out_path.suffix + ".nodes.json")
    nodes_side.write_text(
        _json.dumps({"nodes": node_coords}, separators=(",", ":")) + "\n",
        encoding="utf-8")
    from meridian.routing.directionality import summarize_edges
    directionality = summarize_edges(edges)
    return {
        "generation_id": meta.get("generation_id"),
        "nodes": len(node_ids),
        "edges": len(edges),
        "bytes": size,
        "restrictions": n_restr,
        "restrictions_path": str(side),
        "nodes_path": str(nodes_side),
        "directionality": directionality,
        "load_s": round(load_s, 3),
        "write_s": round(write_s, 3),
        "out": str(out_path),
    }


def main() -> int:
    import json
    ap = argparse.ArgumentParser()
    ap.add_argument("--package", type=Path, default=DEFAULT_PKG)
    ap.add_argument(
        "--out", type=Path,
        default=ROOT / "data/artifacts/routing/graph/de_active.mrgbin")
    ap.add_argument(
        "--publish", action="store_true",
        help="also put MRGBIN01 into content-addressed object store")
    ap.add_argument(
        "--store-root", type=Path, default=None,
        help="LocalStore root for --publish (default: MERIDIAN_STORE or temp)")
    ap.add_argument(
        "--catalogue", type=Path, default=None,
        help="optional JSON artefact catalogue path to register after publish")
    args = ap.parse_args()
    if not args.package.is_file():
        print(json.dumps({"error": f"missing package {args.package}"}))
        return 2
    info = export(args.package, args.out)
    if args.publish:
        from meridian.routing import mrgbin_publish
        from meridian.storage import LocalStore, open_store
        if args.store_root is not None:
            store = LocalStore(str(args.store_root))
        elif os.environ.get("MERIDIAN_STORE"):
            store = open_store()
        else:
            store = LocalStore(str(ROOT / "data/artifacts/object-store"))
        rec = mrgbin_publish.publish_file(
            args.out, store=store,
            generation_id=info.get("generation_id"),
            directionality=info.get("directionality"))
        info["mrgbin_artifact"] = rec
        info["mrgbin_verify"] = mrgbin_publish.verify_record(rec, store=store)
        if args.catalogue is not None:
            info["catalogue_entry"] = mrgbin_publish.register_catalogue(
                rec, args.catalogue)
    print(json.dumps(info, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
