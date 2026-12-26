"""Regional offline routing graph packages (GEO-0009 workstream C).

Exports a ``routing_graph_generations`` row — optionally clipped to a
bounding box — into a single gzipped-JSON file that can be integrity-
verified and loaded without PostGIS. ``OfflineRoutingService``
(meridian.routing.offline) builds profile/objective graphs from the
package via ``RoutingGraph.from_topology`` and answers route / matrix /
nearest / isochrone / map-match locally.

Format ``meridian.routing.package`` v1::

    {
      "format": "meridian.routing.package",
      "version": 1,
      "meta": { generation_id, source_dataset_id, licence_domains,
                graph_stats, bbox_filter, exported_bbox, counts,
                created_at, created_by, payload_sha256 },
      "payload": {
        "nodes":        [[node_id, lon, lat], ...],
        "edges":        [{edge_id, from_node, to_node, coords,
                          length_m, road_class, road_kind, name,
                          oneway, access_vehicle, access_bicycle,
                          access_foot, maxspeed_kmh, surface, toll,
                          source_feature_id, licence_domain}, ...],
        "restrictions": [[via_node, in_edge, out_edge, kind], ...]
      }
    }

Bbox clipping keeps every edge that INTERSECTS the box whole — edges
crossing the boundary retain full geometry and endpoint nodes outside
the box, so the exported subgraph stays topologically valid. The clip
is descriptive, not a hard cut: routes may legitimately use geometry
slightly outside ``bbox_filter``.

Integrity: ``meta.payload_sha256`` is the SHA-256 of the canonical
JSON encoding of ``payload`` (sorted keys, no whitespace). ``verify``
recomputes it; ``load`` refuses tampered files unless ``verify=False``.

Content-addressed publication (``publish``): the gzipped package is
written through ``ObjectStore.put_file`` under kind ``routing/graph``.
Only a locator record is merged into ``routing_graph_generations.stats``
under the ``package`` key — never the graph payload itself. The durable
identity is the content-addressed ``key`` (``routing/graph/<sha256>.…``);
machine-local ``file://`` URIs are not the catalogue contract.
"""
from __future__ import annotations

import gzip
import hashlib
import io
import json
import math
import os
import sys
import tempfile
from datetime import datetime, UTC

FORMAT_ID = "meridian.routing.package"
FORMAT_VERSION = 1
SUFFIX = ".mrgpkg.json.gz"
STORE_KIND = "routing/graph"
STORE_EXT = "mrgpkg.json.gz"

_EDGE_COLS = ("edge_id", "from_node", "to_node", "coords", "length_m",
              "road_class", "road_kind", "name", "oneway",
              "access_vehicle", "access_bicycle", "access_foot",
              "maxspeed_kmh", "surface", "toll", "source_feature_id",
              "licence_domain")


def _canonical(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")


def _sha256(obj) -> str:
    return hashlib.sha256(_canonical(obj)).hexdigest()


def _check_bbox(bbox):
    if bbox is None:
        return None
    if len(bbox) != 4:
        raise ValueError("bbox must be [minx, miny, maxx, maxy]")
    minx, miny, maxx, maxy = (float(v) for v in bbox)
    if not (-180 <= minx < maxx <= 180 and -90 <= miny < maxy <= 90):
        raise ValueError(f"bbox out of range or inverted: {bbox}")
    return [minx, miny, maxx, maxy]


def export(conn, generation_id: str, out_path: str,
           bbox: list | None = None, actor: str = "meridian/routing",
           ) -> dict:
    """Write a package file for `generation_id` and return its meta."""
    bbox = _check_bbox(bbox)
    gid = str(generation_id)
    gen = conn.execute(
        "SELECT source_dataset_id, node_count, edge_count, minx, miny,"
        " maxx, maxy, licence_domains, stats"
        " FROM routing_graph_generations WHERE generation_id=%s",
        (gid,)).fetchone()
    if gen is None:
        raise ValueError(f"unknown routing generation {gid}")

    edge_where = "generation_id=%s"
    params: list = [gid]
    if bbox is not None:
        edge_where += (" AND ST_Intersects(geom, ST_MakeEnvelope"
                       "(%s,%s,%s,%s,4326))")
        params += bbox
    edge_rows = conn.execute(
        "SELECT edge_id, from_node, to_node,"  # nosec B608  # noqa: S608 — edge_where is internal literals; values bound via %s
        " ST_AsGeoJSON(geom)::json->>'coordinates' coords,"
        " length_m, road_class, road_kind, name, oneway,"
        " access_vehicle, access_bicycle, access_foot,"
        " maxspeed_kmh, surface, toll, source_feature_id,"
        " licence_domain"
        f" FROM routing_edges WHERE {edge_where} ORDER BY edge_id",
        params).fetchall()

    edges = []
    node_ids: set[int] = set()
    edge_ids: set[int] = set()
    minx = miny = math.inf
    maxx = maxy = -math.inf
    for r in edge_rows:
        e = {
            "edge_id": int(r[0]), "from_node": int(r[1]),
            "to_node": int(r[2]),
            "coords": json.loads(r[3]),
            "length_m": float(r[4]),
            "road_class": r[5], "road_kind": r[6], "name": r[7],
            "oneway": r[8] or "unknown",
            "access_vehicle": r[9], "access_bicycle": r[10],
            "access_foot": r[11],
            "maxspeed_kmh": (float(r[12]) if r[12] is not None else None),
            "surface": r[13], "toll": r[14],
            "source_feature_id": r[15], "licence_domain": r[16]}
        edges.append(e)
        edge_ids.add(e["edge_id"])
        node_ids.update((e["from_node"], e["to_node"]))
        for lon, lat in e["coords"]:
            minx, maxx = min(minx, lon), max(maxx, lon)
            miny, maxy = min(miny, lat), max(maxy, lat)

    nodes = []
    if node_ids:
        nrows = conn.execute(
            "SELECT node_id, ST_X(point), ST_Y(point)"
            " FROM routing_nodes WHERE generation_id=%s"
            " AND node_id = ANY(%s) ORDER BY node_id",
            (gid, sorted(node_ids))).fetchall()
        nodes = [[int(r[0]), float(r[1]), float(r[2])] for r in nrows]
        present = {n[0] for n in nodes}
        missing = node_ids - present
        if missing:
            raise ValueError(
                f"{len(missing)} edge endpoint nodes missing from "
                f"routing_nodes (corrupt generation?)")

    restrictions = []
    if edge_ids:
        for via, ein, eout, kind in conn.execute(
                "SELECT via_node, in_edge, out_edge, kind"
                " FROM routing_turn_restrictions WHERE generation_id=%s"
                " ORDER BY via_node, in_edge, out_edge, kind",
                (gid,)):
            if int(ein) in edge_ids and int(eout) in edge_ids \
                    and int(via) in node_ids:
                restrictions.append([int(via), int(ein), int(eout),
                                     kind])

    payload = {"nodes": nodes, "edges": edges,
               "restrictions": restrictions}
    stats = gen[8] if isinstance(gen[8], dict) else (
        json.loads(gen[8]) if gen[8] else {})
    from .directionality import summarize_edges
    directionality = summarize_edges(edges)
    meta = {
        "format": FORMAT_ID,
        "version": FORMAT_VERSION,
        "generation_id": gid,
        "source_dataset_id": gen[0],
        "licence_domains": list(gen[7] or []),
        "graph_stats": stats,
        "directionality": directionality,
        "generation_counts": {"nodes": gen[1], "edges": gen[2],
                              "bbox": [gen[3], gen[4], gen[5], gen[6]]},
        "bbox_filter": bbox,
        "exported_bbox": ([minx, miny, maxx, maxy]
                          if edges else None),
        "counts": {"nodes": len(nodes), "edges": len(edges),
                   "restrictions": len(restrictions)},
        "created_at": datetime.now(UTC).isoformat(),
        "created_by": actor,
        "payload_sha256": _sha256(payload),
    }
    doc = {"format": FORMAT_ID, "version": FORMAT_VERSION,
           "meta": meta, "payload": payload}

    out_path = os.path.abspath(out_path)
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    with gzip.open(out_path, "wt", encoding="utf-8") as f:
        json.dump(doc, f, separators=(",", ":"), ensure_ascii=False)
    meta["package_bytes"] = os.path.getsize(out_path)
    meta["package_path"] = out_path
    return meta


def _read_doc(path: str) -> dict:
    with gzip.open(path, "rt", encoding="utf-8") as f:
        doc = json.load(f)
    if not isinstance(doc, dict) or doc.get("format") != FORMAT_ID:
        raise ValueError(f"{path} is not a {FORMAT_ID} package")
    if doc.get("version") != FORMAT_VERSION:
        raise ValueError(
            f"unsupported package version {doc.get('version')}")
    return doc


def verify(path: str) -> dict:
    """Recompute the payload digest. Returns a result dict, never raises
    for content problems — callers inspect ``ok``."""
    try:
        doc = _read_doc(path)
    except Exception as exc:  # unreadable/corrupt gzip or JSON
        return {"ok": False, "error": f"unreadable: {exc}"}
    meta = doc.get("meta") or {}
    payload = doc.get("payload")
    if payload is None:
        return {"ok": False, "error": "missing payload"}
    actual = _sha256(payload)
    expected = meta.get("payload_sha256")
    ok = actual == expected
    return {"ok": ok,
            "generation_id": meta.get("generation_id"),
            "counts": meta.get("counts"),
            "licence_domains": meta.get("licence_domains"),
            "expected_sha256": expected, "actual_sha256": actual,
            "package_bytes": os.path.getsize(path)}


def load(path: str, verify_integrity: bool = True):
    """Load a package -> (meta, topo, restrictions).

    ``topo`` is the dict shape ``RoutingGraph.from_topology`` consumes:
    ``{"nodes": [(id,(lon,lat))], "edges": [{...}]}`` where each edge
    carries top-level ``access_*`` attributes. ``restrictions`` maps
    ``(via_node, in_edge_id, out_edge_id) -> [kinds]``.
    """
    doc = _read_doc(path)
    if verify_integrity:
        v = verify(path)
        if not v["ok"]:
            raise ValueError(
                f"package integrity check failed: {v.get('error') or 'sha256 mismatch'}")
    return _doc_to_topo(doc)


def _doc_to_topo(doc: dict):
    meta, payload = doc["meta"], doc["payload"]
    topo = {
        "nodes": [(n[0], (n[1], n[2])) for n in payload["nodes"]],
        "edges": payload["edges"],
    }
    restrictions: dict[tuple, list] = {}
    for via, ein, eout, kind in payload["restrictions"]:
        restrictions.setdefault((via, ein, eout), []).append(kind)
    return meta, topo, restrictions


def _read_doc_bytes(data: bytes) -> dict:
    with gzip.GzipFile(fileobj=io.BytesIO(data), mode="rb") as gz:
        doc = json.loads(gz.read().decode("utf-8"))
    if not isinstance(doc, dict) or doc.get("format") != FORMAT_ID:
        raise ValueError(f"bytes are not a {FORMAT_ID} package")
    if doc.get("version") != FORMAT_VERSION:
        raise ValueError(
            f"unsupported package version {doc.get('version')}")
    return doc


def verify_bytes(data: bytes) -> dict:
    """Integrity check over in-memory package bytes."""
    try:
        doc = _read_doc_bytes(data)
    except Exception as exc:
        return {"ok": False, "error": f"unreadable: {exc}"}
    meta = doc.get("meta") or {}
    payload = doc.get("payload")
    if payload is None:
        return {"ok": False, "error": "missing payload"}
    actual = _sha256(payload)
    expected = meta.get("payload_sha256")
    return {"ok": actual == expected,
            "generation_id": meta.get("generation_id"),
            "counts": meta.get("counts"),
            "licence_domains": meta.get("licence_domains"),
            "expected_sha256": expected, "actual_sha256": actual,
            "package_bytes": len(data)}


def verify_structure(path: str, *, verify_integrity: bool = True) -> dict:
    """Integrity check plus graph structure / directionality QC.

    Does not invent one-way attributes. Folded QC uses ``graph_qc`` and
    ``directionality.summarize_edges`` on the package payload.
    """
    from meridian.routing.directionality import summarize_edges
    from meridian.routing.graph_qc import (
        dangling_endpoint_report,
        validate_edge_records,
    )
    from meridian.routing.turn_qc import validate_restrictions

    integrity = verify(path) if verify_integrity else {"ok": True, "skipped": True}
    if verify_integrity and not integrity.get("ok"):
        return {
            "ok": False,
            "integrity": integrity,
            "error": integrity.get("error") or "integrity_failed",
        }
    try:
        doc = _read_doc(path)
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "integrity": integrity, "error": f"unreadable: {exc}"}
    payload = doc.get("payload") or {}
    edges = payload.get("edges") or []
    nodes_raw = payload.get("nodes") or []
    nodes = []
    for n in nodes_raw:
        if isinstance(n, (list, tuple)) and n:
            nodes.append({"node_id": n[0]})
        elif isinstance(n, dict):
            nodes.append(n)
    edge_qc = validate_edge_records(edges)
    dangling = dangling_endpoint_report(edges, nodes)
    directionality = summarize_edges(edges)
    restrictions = payload.get("restrictions") or []
    # turn_qc expects mapping rows; package stores tuples
    restr_rows = []
    for row in restrictions:
        if isinstance(row, (list, tuple)) and len(row) >= 4:
            restr_rows.append({
                "via_node": row[0],
                "in_edge_id": row[1],
                "out_edge_id": row[2],
                "kind": row[3],
            })
        elif isinstance(row, dict):
            restr_rows.append(row)
    edge_ids = [
        e.get("edge_id", e.get("id"))
        for e in edges if isinstance(e, dict)
    ]
    node_ids = [n.get("node_id") for n in nodes if isinstance(n, dict)]
    turn = validate_restrictions(
        restr_rows, edge_ids=edge_ids, node_ids=node_ids)
    ok = (
        bool(integrity.get("ok"))
        and bool(edge_qc.get("ok"))
        and bool(dangling.get("ok"))
        and bool(turn.get("ok"))
    )
    return {
        "ok": ok,
        "integrity": integrity,
        "edge_qc": edge_qc,
        "dangling": dangling,
        "directionality": directionality,
        "turn_qc": turn,
        "generation_id": (doc.get("meta") or {}).get("generation_id"),
        "note": (
            "Structure QC on package payload — unknown oneway remains "
            "exploratory; does not invent directionality."
        ),
    }


def load_bytes(data: bytes, verify_integrity: bool = True):
    """Load a package from gzipped bytes -> (meta, topo, restrictions)."""
    doc = _read_doc_bytes(data)
    if verify_integrity:
        v = verify_bytes(data)
        if not v["ok"]:
            raise ValueError(
                f"package integrity check failed: "
                f"{v.get('error') or 'sha256 mismatch'}")
    return _doc_to_topo(doc)


def package_record(conn, generation_id: str) -> dict | None:
    """Return ``stats.package`` for a generation, or None."""
    row = conn.execute(
        "SELECT stats->%s FROM routing_graph_generations"
        " WHERE generation_id=%s",
        ("package", str(generation_id))).fetchone()
    if row is None:
        raise ValueError(f"unknown routing generation {generation_id}")
    pkg = row[0]
    if pkg is None:
        return None
    if isinstance(pkg, str):
        pkg = json.loads(pkg)
    return pkg if isinstance(pkg, dict) else None


def publish(conn, generation_id: str, store=None, bbox: list | None = None,
            actor: str = "meridian/routing",
            ) -> dict:
    """Export a generation into the object store and record the locator.

    Returns the ``stats.package`` record. Durable identity is the
    content-addressed ``key`` — not a developer absolute path. The graph
    payload is never written into Postgres JSONB.
    """
    from ..storage import open_store, sha256_file

    store = store or open_store()
    gid = str(generation_id)
    fd, tmp = tempfile.mkstemp(suffix=SUFFIX, prefix="mrgpkg-")
    os.close(fd)
    try:
        meta = export(conn, gid, tmp, bbox=bbox, actor=actor)
        ref = store.put_file(
            STORE_KIND, tmp, ext=STORE_EXT,
            content_type="application/gzip")
        # put_file builds key as kind/sha256.ext — verify digest match
        file_sha, size = sha256_file(tmp)
        if ref.sha256 != file_sha or ref.size_bytes != size:
            raise ValueError(
                "store publish digest mismatch "
                f"(file={file_sha}/{size} store={ref.sha256}/{ref.size_bytes})")
        key = f"{STORE_KIND}/{ref.sha256}.{STORE_EXT}"
        record = {
            "format": STORE_EXT,
            "package_format": FORMAT_ID,
            "package_version": FORMAT_VERSION,
            "key": key,
            "sha256": ref.sha256,
            "size_bytes": ref.size_bytes,
            "payload_sha256": meta["payload_sha256"],
            "counts": meta["counts"],
            "bbox_filter": meta.get("bbox_filter"),
            "exported_bbox": meta.get("exported_bbox"),
            "licence_domains": meta.get("licence_domains"),
            "published_at": datetime.now(UTC).isoformat(),
            "published_by": actor,
            # informational only — resolution uses ``key`` + open_store()
            "backend": ref.backend,
        }
        conn.execute(
            "UPDATE routing_graph_generations SET stats ="
            " COALESCE(stats, '{}'::jsonb) || %s::jsonb"
            " WHERE generation_id=%s",
            (json.dumps({"package": record}), gid))
        return record
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass


def load_from_store(package_meta: dict, store=None,
                    verify_integrity: bool = True):
    """Load (meta, topo, restrictions) using a ``stats.package`` record."""
    from ..storage import open_store, sha256_hex

    if not isinstance(package_meta, dict) or not package_meta.get("key"):
        raise ValueError("package_meta must include content-addressed key")
    store = store or open_store()
    data = store.get_key(package_meta["key"])
    expected = package_meta.get("sha256")
    if expected and sha256_hex(data) != expected:
        raise ValueError(
            f"package object sha256 mismatch for key {package_meta['key']}")
    return load_bytes(data, verify_integrity=verify_integrity)


def load_generation(conn, generation_id: str, store=None,
                    verify_integrity: bool = True):
    """Resolve ``stats.package`` for a generation and load it from the store."""
    pkg = package_record(conn, generation_id)
    if pkg is None:
        raise ValueError(
            f"generation {generation_id} has no published package artifact")
    return load_from_store(pkg, store=store,
                           verify_integrity=verify_integrity)


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(
        prog="python -m meridian.routing.package",
        description="Export/verify Meridian offline routing packages")
    sub = ap.add_subparsers(dest="cmd", required=True)
    pe = sub.add_parser("export", help="export a generation to a package file")
    pe.add_argument("--generation", required=True)
    pe.add_argument("--out", required=True)
    pe.add_argument("--bbox", nargs=4, type=float, default=None,
                    metavar=("MINX", "MINY", "MAXX", "MAXY"))
    pp = sub.add_parser(
        "publish",
        help="export into the object store and record stats.package")
    pp.add_argument("--generation", required=True)
    pp.add_argument("--bbox", nargs=4, type=float, default=None,
                    metavar=("MINX", "MINY", "MAXX", "MAXY"))
    pv = sub.add_parser("verify", help="verify package integrity")
    pv.add_argument("package")
    args = ap.parse_args(argv)

    if args.cmd == "verify":
        res = verify(args.package)
        print(json.dumps(res, indent=2))
        return 0 if res["ok"] else 1

    from ..db import connect
    conn = connect()
    try:
        if args.cmd == "publish":
            record = publish(conn, args.generation, bbox=args.bbox)
            conn.commit()
            print(json.dumps(record, indent=2))
            return 0
        meta = export(conn, args.generation, args.out, bbox=args.bbox)
    finally:
        conn.close()
    print(json.dumps({k: meta[k] for k in
                      ("generation_id", "counts", "exported_bbox",
                       "package_bytes", "package_path")}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
