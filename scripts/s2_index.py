#!/usr/bin/env python3
"""Compute a spectral index for a lon/lat window from a Sentinel-2 L2A scene
read directly from the public COGs (windowed range reads, no full download).
The scene's STAC item supplies the per-band scale/offset, the processing
baseline and the asset URLs, which are recorded in the output JSON.

  python scripts/s2_index.py --item-url <STAC item URL> --index ndvi \
      --bbox 9.0,46.87,9.3,47.1 --out /path/ndvi.tif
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
    ap.add_argument("--bbox", required=True, help="west,south,east,north")
    ap.add_argument("--out", required=True)
    ap.add_argument("--no-scl", action="store_true")
    ap.add_argument("--assume-offset", type=float, default=None,
                    help="OVERRIDE the item's declared offset for all bands; use only "
                         "with evidence the declared value is wrong (recorded in the output)")
    a = ap.parse_args()
    if urllib.parse.urlparse(a.item_url).scheme not in ("http", "https"):
        print(json.dumps({"error": "item_url must be an http(s) URL"}))
        return 1
    from meridian.raster import indices as ix
    from meridian.raster.s2_offset import resolve_s2_offset
    item = json.loads(urllib.request.urlopen(urllib.request.Request(  # nosec B310  # noqa: S310 — scheme validated above; operator-supplied CLI arg
        a.item_url, headers={"User-Agent": "meridian-raster/1.0"}), timeout=60).read())
    p = item["properties"]
    need = {"ndvi": ("nir", "red"), "ndwi": ("green", "nir")}[a.index]
    bands = {}
    offset_evidence = None
    for k in need:
        asset = item["assets"][k]
        rb = (asset.get("raster:bands") or [{}])[0]
        if "scale" not in rb or "offset" not in rb:
            print(json.dumps({"error": f"{k}: no scale/offset in item metadata"}))
            return 1
        try:
            # raster:bands.offset is unreliable for sentinel-2-l2a
            # (earth-search issue #71); the authoritative per-item signal is
            # earthsearch:boa_offset_applied — verified, not assumed.
            res = resolve_s2_offset(p, rb["offset"], a.assume_offset)
        except ValueError as exc:
            print(json.dumps({"error": "offset_contradiction", "detail": str(exc)},
                             indent=1))
            return 4
        offset_evidence = offset_evidence or res
        bands[k] = {"path": "/vsicurl/" + asset["href"], "href": asset["href"],
                    "scale": rb["scale"], "offset": res["used"],
                    "declared_offset": rb["offset"], "nodata": rb.get("nodata")}
    declared = {k: v["declared_offset"] for k, v in bands.items()}
    scl = None if a.no_scl else {"path": "/vsicurl/" + item["assets"]["scl"]["href"]}
    w, s, e, n = (float(x) for x in a.bbox.split(","))
    try:
        info = ix.compute_index_cog(a.index, bands, {"west": w, "south": s, "east": e, "north": n},
                                    a.out, scl=scl)
    except ix.OffsetInconsistent as exc:
        print(json.dumps({"error": "offset_inconsistent", "detail": str(exc),
                          "hint": "inspect the DN distribution; if the pixels carry no offset use "
                                  "--assume-offset 0 and record the evidence"}, indent=1))
        return 3
    info["offset_evidence"] = offset_evidence
    if a.assume_offset is not None:
        info["offset_override"] = {"declared": declared, "used": a.assume_offset}
    info["scene"] = {"id": item["id"], "datetime": p["datetime"],
                     "cloud_cover": p.get("eo:cloud_cover"),
                     "processing_baseline": p.get("s2:processing_baseline"),
                     "platform": p.get("platform"), "item_url": a.item_url}
    print(json.dumps(info, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
