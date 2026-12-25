#!/usr/bin/env python3
"""Publish a Sentinel-2 spectral index for a lon/lat window through the
governed `raster_index` workflow (compute -> COG ingest -> tileset -> activate).

The scene's STAC item supplies asset URLs, scale/offset and provenance. A
declared offset that the pixels contradict makes the workflow FAIL (see
meridian/raster/indices.py); `--assume-offset` is an explicit, recorded
override for an analyst who has checked the DN distribution.
"""
import argparse
import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--item-url", required=True)
    ap.add_argument("--index", default="ndvi")
    ap.add_argument("--bbox", required=True)
    ap.add_argument("--key", required=True, help="asset key prefix, e.g. eo/ndvi/<scene>/<region>")
    ap.add_argument("--assume-offset", type=float, default=None)
    ap.add_argument("--min-zoom", type=int, default=6)
    ap.add_argument("--max-zoom", type=int, default=13)
    ap.add_argument("--run-tag", default="1")
    a = ap.parse_args()
    if urllib.parse.urlparse(a.item_url).scheme not in ("http", "https"):
        print(json.dumps({"error": "item_url must be an http(s) URL"}))
        return 1
    from meridian.db import connect
    from meridian.pipeline import build_engine
    from meridian.raster.s2_offset import resolve_s2_offset
    from meridian.workflow.worker import Worker
    item = json.loads(urllib.request.urlopen(urllib.request.Request(  # nosec B310  # noqa: S310 — scheme validated above; operator-supplied CLI arg
        a.item_url, headers={"User-Agent": "meridian-raster/1.0"}), timeout=60).read())
    p = item["properties"]
    need = {"ndvi": ("nir", "red"), "ndwi": ("green", "nir")}[a.index]
    bands = {}
    offset_evidence = None
    for k in need:
        asset = item["assets"][k]
        rb = (asset.get("raster:bands") or [{}])[0]
        try:
            # raster:bands.offset is unreliable for sentinel-2-l2a
            # (earth-search issue #71); earthsearch:boa_offset_applied is the
            # authoritative per-item signal — verified before publishing.
            res = resolve_s2_offset(p, rb["offset"], a.assume_offset)
        except ValueError as exc:
            print(json.dumps({"error": "offset_contradiction", "detail": str(exc)},
                             indent=1))
            return 4
        offset_evidence = offset_evidence or res
        bands[k] = {"path": "/vsicurl/" + asset["href"], "href": asset["href"],
                    "scale": rb["scale"], "offset": res["used"],
                    "declared_offset": rb["offset"], "nodata": rb.get("nodata")}
    w, s, e, n = (float(x) for x in a.bbox.split(","))
    scene = {"id": item["id"], "datetime": p["datetime"], "cloud_cover": p.get("eo:cloud_cover"),
             "processing_baseline": p.get("s2:processing_baseline"), "platform": p.get("platform"),
             "item_url": a.item_url,
             "offset_evidence": offset_evidence,
             "offset_override_reason": None if a.assume_offset is None else
             "analyst override; consistent with item offset evidence "
             f"({offset_evidence['evidence']} → {offset_evidence['expected']}) "
             "(see RESULTS_M9 section 13)"}
    conn = connect()
    eng = build_engine(conn)
    asset_key = f"{a.key}/v1"
    sub = eng.submit("raster_index", {
        "dataset_id": "sentinel-2-cogs", "index": a.index,
        "bounds": {"west": w, "south": s, "east": e, "north": n},
        "bands": bands, "scl": {"path": "/vsicurl/" + item["assets"]["scl"]["href"]},
        "scene": scene, "asset_key": asset_key, "version": 1,
        "licence_domains": ["open"],
        "attribution": "Contains modified Copernicus Sentinel data " + p["datetime"][:4],
        "acquired_at": p["datetime"],
        "source_meta": {"item_url": a.item_url, "scene_id": item["id"]},
        "tileset_key": a.key.replace("/", "-"), "min_zoom": a.min_zoom, "max_zoom": a.max_zoom,
        "tileset_config": {"bands": [1], "format": "png", "tile_size": 256,
                           "colormap": a.index if a.index == "ndvi" else "gray",
                           "resampling": "nearest"}},
        f"raster-index-{asset_key}-r{a.run_tag}")
    conn.commit()
    Worker(eng, worker_id="s2-index", lease_ttl=900).run_loop()
    conn.commit()
    st, err = conn.execute("SELECT status, error FROM workflows WHERE workflow_id=%s",
                           (sub["workflow_id"],)).fetchone()
    stages = conn.execute("SELECT stage, status FROM workflow_stages WHERE workflow_id=%s ORDER BY seq",
                          (sub["workflow_id"],)).fetchall()
    print(json.dumps({"workflow": sub["workflow_id"], "status": st, "stages": stages,
                      "error": err if st != "completed" else None}, default=str, indent=1))
    return 0 if st == "completed" else 1


if __name__ == "__main__":
    sys.exit(main())
