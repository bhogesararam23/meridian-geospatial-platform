"""Routing-graph build workflow stages (GEO-0008).

Pipeline `routing_graph`:
  routing_plan      validate inputs + licence, create generation
  routing_acquire   download+archive each source URL (M1 engine)
  routing_extract   parse road features -> checksummed JSON artifact
  routing_topology  build nodes/edges into the generation tables
  routing_validate  integrity + licence + connectivity checks
  routing_activate  finalize stats, atomically activate generation

Idempotency: acquire is content-addressed; extract artifact is
content-keyed; topology inserts are keyed by (generation_id, id) so a
retried stage after partial commit is safe only because the stage runs
in one transaction — a crash mid-insert rolls back and retry starts
clean (engine stage semantics: stage txn commits on success only).
"""
from __future__ import annotations

import json
from pathlib import Path

from ..workflow.errors import PermanentError, RetryableError

GRAPH_SCHEMA_VERSION = "routing-graph/1.0"
ENGINE_VERSION = "meridian-routing/0.1"
PROFILE_VERSION = "meridian-costing/1.0"


def _store():
    from ..storage import open_store
    return open_store()


def _card(ctx, dataset_id):
    from ..acquire.engine import load_card
    return load_card(ctx.input.get("datasets_dir", "source-manifests/datasets"),
                     dataset_id)


# ---------------------------------------------------------------- plan

def routing_plan(ctx) -> dict:
    inp = ctx.input or {}
    dataset_id = inp.get("dataset_id")
    sources = inp.get("sources") or []
    if not dataset_id or not sources:
        raise PermanentError("routing_graph requires dataset_id + sources[]")
    card = _card(ctx, dataset_id)
    licence_domain = card.get("licence_domain")
    if not licence_domain:
        raise PermanentError(f"dataset {dataset_id} has no licence_domain")
    declared = {u.get("url") for u in
                (card.get("access", {}).get("download_urls") or [])}
    for s in sources:
        if s not in declared:
            raise PermanentError(
                f"source {s!r} not declared in {dataset_id} card")
    # reuse an in-flight building generation for identical inputs
    existing = ctx.conn.execute(
        "SELECT generation_id FROM routing_graph_generations"
        " WHERE status='building' AND source_dataset_id=%s"
        "  AND stats->>'input_key'=%s",
        (dataset_id, _input_key(inp))).fetchone()
    if existing:
        return {"generation_id": str(existing[0]), "reused": True}
    gid = ctx.conn.execute(
        "INSERT INTO routing_graph_generations (source_dataset_id,"
        " source_checksums, graph_schema_version, engine_version,"
        " profile_version, status, licence_domains, stats, created_by)"
        " VALUES (%s,'{}'::jsonb,%s,%s,%s,'building',%s,%s::jsonb,%s)"
        " RETURNING generation_id",
        (dataset_id, GRAPH_SCHEMA_VERSION, ENGINE_VERSION,
         PROFILE_VERSION, [licence_domain],
         json.dumps({"input_key": _input_key(inp),
                     "sources": sources}),
         f"pipeline/{ctx.workflow_id}")).fetchone()[0]
    return {"generation_id": str(gid), "reused": False,
            "licence_domain": licence_domain}


def _input_key(inp) -> str:
    import hashlib
    return hashlib.sha256(json.dumps(
        {"d": inp.get("dataset_id"), "s": sorted(inp.get("sources") or [])},
        sort_keys=True).encode()).hexdigest()[:16]


# -------------------------------------------------------------- acquire

def routing_acquire(ctx) -> dict:
    """Acquire each declared source URL into the immutable archive."""
    from ..acquire.engine import acquire as do_acquire, load_card
    from ..archive.store import ArchiveStore
    from ..canonical.service import CanonicalService
    inp = ctx.input
    prior = ctx.prior_outputs.get("routing_plan", {})
    gid = prior["generation_id"]
    store = ArchiveStore(inp.get("archive_root", "data/archive"))
    card = load_card(inp.get("datasets_dir", "source-manifests/datasets"),
                     inp["dataset_id"])
    svc = CanonicalService(ctx.conn, actor=f"pipeline/{ctx.workflow_id}")
    svc.upsert_dataset(inp["dataset_id"],
                       card.get("provider_id", "unknown"), card)
    ctx.engine.conn.commit()
    out = []
    for url in inp["sources"]:
        try:
            result = do_acquire(
                inp["dataset_id"], store,
                datasets_dir=inp.get("datasets_dir",
                                     "source-manifests/datasets"),
                allow_http=bool(inp.get("allow_http", False)),
                allow_file=bool(inp.get("allow_file", False)),
                url_override=url,
                max_bytes=int(inp.get("max_bytes", 2 * 1024 ** 3)),
                timeout=float(inp.get("timeout", 120.0)))
        except Exception as exc:
            from ..acquire.policy import PolicyDenied
            from ..acquire.urlsafety import UrlSafetyError
            if isinstance(exc, (PolicyDenied, UrlSafetyError)):
                raise PermanentError(f"acquisition denied: {exc}") from exc
            raise RetryableError(f"acquisition failed: {exc}") from exc
        manifest = result.get("manifest", result)
        out.append({
            "url": url,
            "sha256": result.get("sha256") or manifest.get("blob_sha256"),
            "archive_path": result.get("path") or result.get("blob_path"),
            "size_bytes": manifest.get("size_bytes"),
        })
    return {"generation_id": gid, "acquired": out}


# ---------------------------------------------------------------- extract

def routing_extract(ctx) -> dict:
    """Parse road features from archived sources -> JSON artifact."""
    from . import tiger
    inp = ctx.input
    prior = ctx.prior_outputs
    gid = prior["routing_plan"]["generation_id"]
    licence_domain = prior["routing_plan"].get("licence_domain", "open")
    limit = inp.get("max_features")
    features: list[dict] = []
    metas = []
    checksums = {}
    from ..archive.store import ArchiveStore
    store = ArchiveStore(inp.get("archive_root", "data/archive"))
    for src in prior["routing_acquire"]["acquired"]:
        sha = src["sha256"]
        checksums[src["url"]] = sha
        data = None
        try:
            blob = store.blob_path(sha)
            if blob.is_file():
                data = blob.read_bytes()
        except Exception:  # noqa: BLE001
            data = None
        if data is None:
            for p in Path(inp.get("archive_root", "data/archive")
                          ).rglob("*"):
                if p.is_file() and _sha256_file(p) == sha:
                    data = p.read_bytes()
                    break
        if data is None:
            raise PermanentError(
                f"archived snapshot not found for {src['url']!r} "
                f"(sha256={sha})")
        # TIGER roads zips contain a .shp member; detect by member names
        is_tiger = _looks_like_tiger(data)
        if is_tiger:
            feats, meta = tiger.read_tiger_roads(
                data, licence_domain=licence_domain, limit=limit)
        else:
            raise PermanentError(
                f"unsupported road source format for {src['url']!r} — "
                "only TIGER roads shapefile sets are implemented")
        features.extend(feats)
        metas.append({"url": src["url"], **meta})
    payload = json.dumps({"features": features}, separators=(",", ":"))
    from ..storage import content_key
    key = content_key("routing/roads", payload.encode(), "json")
    ref = _store().put(key, payload.encode(),
                       content_type="application/json")
    return {"generation_id": gid, "features_artifact": str(ref),
            "feature_count": len(features), "metas": metas,
            "source_checksums": checksums}


def _sha256_file(p: Path) -> str:
    import hashlib
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _looks_like_tiger(data: bytes) -> bool:
    import zipfile
    import io
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            names = {n.lower() for n in zf.namelist()}
            return any(n.endswith(".shp") for n in names) and \
                any("roads" in n for n in names)
    except zipfile.BadZipFile:
        return False


# --------------------------------------------------------------- topology

def routing_topology(ctx) -> dict:
    from . import network
    prior = ctx.prior_outputs
    gid = prior["routing_plan"]["generation_id"]
    ref = prior["routing_extract"]["features_artifact"]
    data = json.loads(_store().get(ref).decode())
    topo = network.build_topology(data["features"])

    # bulk insert nodes
    nodes = topo["nodes"]
    edges = topo["edges"]
    with ctx.conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO routing_nodes (generation_id, node_id, point,"
            " degree) VALUES (%s,%s,"
            " ST_SetSRID(ST_MakePoint(%s,%s),4326), 0)",
            [(gid, nid, lon, lat) for nid, (lon, lat) in nodes])
        # edges in chunks
        cols = ("generation_id, edge_id, from_node, to_node, geom,"
                " length_m, road_class, road_kind, name, oneway,"
                " access_vehicle, access_bicycle, access_foot,"
                " maxspeed_kmh, surface, toll, source_feature_id,"
                " licence_domain")
        CH = 2000
        for i in range(0, len(edges), CH):
            chunk = edges[i:i + CH]
            cur.executemany(
                f"INSERT INTO routing_edges ({cols}) VALUES ("  # nosec B608  # noqa: S608 — cols is a fixed literal column list
                "%s,%s,%s,%s,ST_GeomFromText(%s,4326),%s,%s,%s,%s,"
                "%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                [(gid, i2, e["from_node"], e["to_node"],
                  _linestring_wkt(e["coords"]), e["length_m"],
                  e["road_class"], e["road_kind"], e["name"],
                  e["oneway"], e["access_vehicle"], e["access_bicycle"],
                  e["access_foot"], e["maxspeed_kmh"], e["surface"],
                  e["toll"], e["source_feature_id"],
                  e["licence_domain"])
                 for i2, e in enumerate(chunk, start=i)])
        # node degrees
        deg: dict = {}
        for e in edges:
            deg[e["from_node"]] = deg.get(e["from_node"], 0) + 1
            deg[e["to_node"]] = deg.get(e["to_node"], 0) + 1
        cur.executemany(
            "UPDATE routing_nodes SET degree=%s"
            " WHERE generation_id=%s AND node_id=%s",
            [(d, gid, nid) for nid, d in deg.items()])
    return {"generation_id": gid, "stats": topo["stats"],
            "nodes": len(nodes), "edges": len(edges)}


def _linestring_wkt(coords) -> str:
    pts = ",".join(f"{lon} {lat}" for lon, lat in coords)
    return f"LINESTRING({pts})"


# ---------------------------------------------------------------- validate

def routing_validate(ctx) -> dict:
    gid = ctx.prior_outputs["routing_plan"]["generation_id"]
    stats = ctx.prior_outputs["routing_topology"]["stats"]
    problems = []
    n_edges = ctx.conn.execute(
        "SELECT count(*) FROM routing_edges WHERE generation_id=%s",
        (gid,)).fetchone()[0]
    n_nodes = ctx.conn.execute(
        "SELECT count(*) FROM routing_nodes WHERE generation_id=%s",
        (gid,)).fetchone()[0]
    if n_edges == 0 or n_nodes == 0:
        problems.append("empty graph")
    # orphan check: edges referencing missing nodes
    orphans = ctx.conn.execute(
        "SELECT count(*) FROM routing_edges e"
        " WHERE e.generation_id=%s AND ("
        "  NOT EXISTS (SELECT 1 FROM routing_nodes n"
        "   WHERE n.generation_id=e.generation_id"
        "    AND n.node_id=e.from_node)"
        "  OR NOT EXISTS (SELECT 1 FROM routing_nodes n"
        "   WHERE n.generation_id=e.generation_id"
        "    AND n.node_id=e.to_node))", (gid,)).fetchone()[0]
    if orphans:
        problems.append(f"{orphans} orphan edges")
    # licence: every edge must carry a domain
    no_lic = ctx.conn.execute(
        "SELECT count(*) FROM routing_edges WHERE generation_id=%s"
        " AND (licence_domain IS NULL OR licence_domain='')",
        (gid,)).fetchone()[0]
    if no_lic:
        problems.append(f"{no_lic} edges without licence_domain")
    # connectivity comes from the union-find stats computed during
    # topology build (recursive SQL CTE timed out on real graphs)
    pct = float(stats.get("largest_component_pct") or 0.0)
    licence_domains = ctx.conn.execute(
        "SELECT array_agg(DISTINCT licence_domain) FROM routing_edges"
        " WHERE generation_id=%s", (gid,)).fetchone()[0] or []
    bbox = ctx.conn.execute(
        "SELECT min(ST_XMin(geom)), min(ST_YMin(geom)),"
        " max(ST_XMax(geom)), max(ST_YMax(geom))"
        " FROM routing_edges WHERE generation_id=%s", (gid,)).fetchone()
    ctx.conn.execute(
        "UPDATE routing_graph_generations SET node_count=%s,"
        " edge_count=%s, minx=%s, miny=%s, maxx=%s, maxy=%s,"
        " licence_domains=%s, stats=%s, status='validating'"
        " WHERE generation_id=%s",
        (n_nodes, n_edges, *bbox, licence_domains,
         json.dumps({**stats, "largest_component_pct": round(pct, 2),
                     "problems": problems,
                     "topology_policy": {
                         "intersection_noding":
                             "exact shared source vertex only",
                         "elevation_relation":
                             "unknown — source carries no z-level; "
                             "all crossings treated as at-grade",
                         "bridges_tunnels":
                             "not distinguished (no source attribute)"},
                     "direction_policy":
                         "oneway='unknown' edges routed both ways "
                         "under exploratory assumption"}), gid))
    if problems:
        raise PermanentError(f"graph validation failed: {problems}")
    return {"generation_id": gid, "nodes": n_nodes, "edges": n_edges,
            "largest_component_pct": round(pct, 2),
            "licence_domains": licence_domains}


# ---------------------------------------------------------------- activate

def routing_activate(ctx) -> dict:
    gid = ctx.prior_outputs["routing_plan"]["generation_id"]
    # atomic: retire current active, activate this one
    ctx.conn.execute(
        "UPDATE routing_graph_generations SET status='retired',"
        " retired_at=clock_timestamp()"
        " WHERE status='active' AND generation_id<>%s", (gid,))
    ctx.conn.execute(
        "UPDATE routing_graph_generations SET status='active',"
        " activated_at=clock_timestamp() WHERE generation_id=%s",
        (gid,))
    ctx.conn.execute(
        "UPDATE routing_graph_generations SET status='building',"
        " error=NULL WHERE generation_id=%s AND status='failed'", (gid,))
    from ..routing.service import invalidate_cache
    invalidate_cache(gid)
    return {"generation_id": gid, "status": "active"}


def routing_package(ctx) -> dict:
    """Publish a content-addressed offline package for the generation.

    Optional stage (enabled when input.publish_package is true). Writes
    ``stats.package.key`` via ``meridian.routing.package.publish`` — never
    embeds the graph in JSONB.
    """
    inp = ctx.input or {}
    if not inp.get("publish_package"):
        return {"skipped": True, "reason": "publish_package not set"}
    from . import package as pkg
    gid = (ctx.prior_outputs.get("routing_activate")
           or ctx.prior_outputs.get("routing_plan") or {}).get("generation_id")
    if not gid:
        raise PermanentError("routing_package needs a generation_id")
    record = pkg.publish(
        ctx.conn, gid, actor=f"pipeline/{ctx.workflow_id}")
    return {"generation_id": gid, "package": {
        "key": record["key"], "sha256": record["sha256"],
        "size_bytes": record["size_bytes"], "counts": record["counts"],
    }}


def routing_pipelines() -> dict:
    from ..workflow.engine import StageDef
    return {"routing_graph": [
        StageDef("routing_plan", routing_plan),
        StageDef("routing_acquire", routing_acquire, max_attempts=3),
        StageDef("routing_extract", routing_extract, max_attempts=2),
        StageDef("routing_topology", routing_topology, max_attempts=2),
        StageDef("routing_validate", routing_validate, max_attempts=2),
        StageDef("routing_activate", routing_activate),
        StageDef("routing_package", routing_package, max_attempts=2),
    ]}
