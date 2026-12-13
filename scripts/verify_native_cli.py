#!/usr/bin/env python3
"""Smoke-check native CLIs when release binaries are present."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    report = {"ok": True, "checks": []}
    geo = None
    for p in (
        ROOT / "native/rust/meridian-geo/target/release/meridian-geo.exe",
        ROOT / "native/rust/meridian-geo/target/release/meridian-geo",
    ):
        if p.is_file():
            geo = p
            break
    if geo:
        out = subprocess.check_output([str(geo), "version"], text=True).strip()
        report["checks"].append({"bin": str(geo.relative_to(ROOT)), "version": out, "ok": "meridian-geo" in out})
        if "meridian-geo" not in out:
            report["ok"] = False
        norm = subprocess.check_output(
            [str(geo), "normalize-name", "--text", "Wilmington, DE"],
            text=True,
        )
        n = json.loads(norm)["normalized"]
        report["checks"].append({"normalize": n, "ok": n == "wilmington de"})
        if n != "wilmington de":
            report["ok"] = False
        tile = json.loads(subprocess.check_output(
            [str(geo), "tile-xy", "--lon", "8.54", "--lat", "47.37",
             "--zoom", "8"],
            text=True,
        ))
        tile_ok = isinstance(tile.get("x"), int) and isinstance(tile.get("y"), int)
        report["checks"].append({"tile_xy": tile, "ok": tile_ok})
        if not tile_ok:
            report["ok"] = False
        simp = subprocess.check_output(
            [str(geo), "simplify-rdp", "--tol", "0.01"],
            input=json.dumps([[0.0, 0.0], [1.0, 0.0], [2.0, 0.0]]),
            text=True,
        )
        simp_pts = json.loads(simp)
        simp_ok = simp_pts == [[0.0, 0.0], [2.0, 0.0]]
        report["checks"].append({"simplify_rdp": simp_pts, "ok": simp_ok})
        if not simp_ok:
            report["ok"] = False
        dest = json.loads(subprocess.check_output(
            [str(geo), "destination", "--lon", "0", "--lat", "0",
             "--bearing", "90", "--distance-m", "0"],
            text=True,
        ))
        dest_ok = abs(dest.get("lon", 99)) < 1e-12 and abs(dest.get("lat", 99)) < 1e-12
        report["checks"].append({"destination_zero": dest, "ok": dest_ok})
        if not dest_ok:
            report["ok"] = False
        rb = json.loads(subprocess.check_output(
            [str(geo), "radius-bbox", "--lon", "0", "--lat", "0",
             "--radius-m", "1000"],
            text=True,
        ))
        rb_ok = rb.get("min_lon", 0) < 0 < rb.get("max_lon", 0)
        report["checks"].append({"radius_bbox": rb, "ok": rb_ok})
        if not rb_ok:
            report["ok"] = False
        interp = json.loads(subprocess.check_output(
            [str(geo), "interpolate-geodesic",
             "--lon1", "0", "--lat1", "0", "--lon2", "10", "--lat2", "0",
             "--fraction", "0.5"],
            text=True,
        ))
        interp_ok = abs(interp.get("lon", 99) - 5.0) < 1e-6
        report["checks"].append({"interpolate_geodesic": interp, "ok": interp_ok})
        if not interp_ok:
            report["ok"] = False
        fr = json.loads(subprocess.check_output(
            [str(geo), "filter-radius",
             "--lon", "0", "--lat", "0", "--radius-m", "2000"],
            input=json.dumps([[0.0, 0.0], [1.0, 0.0], [0.01, 0.0]]),
            text=True,
        ))
        fr_ok = fr.get("indices") == [0, 2]
        report["checks"].append({"filter_radius": fr, "ok": fr_ok})
        if not fr_ok:
            report["ok"] = False
        nl = json.loads(subprocess.check_output(
            [str(geo), "normalize-lon", "--lon", "-181"],
            text=True,
        ))
        nl_ok = abs(nl.get("lon", 99) - 179.0) < 1e-12
        report["checks"].append({"normalize_lon": nl, "ok": nl_ok})
        if not nl_ok:
            report["ok"] = False
        ov = json.loads(subprocess.check_output(
            [str(geo), "overlaps-any"],
            input=json.dumps({
                "doc": [0.0, 0.0, 1.0, 1.0],
                "boxes": [[1.0, 0.5, 2.0, 2.0], [3.0, 3.0, 4.0, 4.0]],
            }),
            text=True,
        ))
        ov_ok = ov.get("overlaps") is True
        report["checks"].append({"overlaps_any": ov, "ok": ov_ok})
        if not ov_ok:
            report["ok"] = False
        eb = json.loads(subprocess.check_output(
            [str(geo), "engine-batch"],
            input=json.dumps({
                "ops": [
                    {"op": "distances", "pairs": [[0, 0, 0, 0]]},
                    {"op": "overlaps", "doc": [0, 0, 1, 1],
                     "boxes": [[0.5, 0.5, 2, 2]]},
                ],
            }),
            text=True,
        ))
        eb_ok = eb.get("count") == 2 and eb["results"][0]["distances_m"] == [0.0]
        report["checks"].append({"engine_batch": eb, "ok": eb_ok})
        if not eb_ok:
            report["ok"] = False
        digraph_payload = {
            "nodes": 4,
            "edges": [[0, 1, 1.0], [1, 2, 1.0], [2, 3, 1.0], [0, 3, 10.0]],
            "source": 0,
            "target": 3,
        }
        mode_costs = {}
        modes_ok = True
        for mode in ("uni", "bi", "alt"):
            p = dict(digraph_payload, mode=mode)
            if mode == "alt":
                p["landmarks"] = 2
            dj = json.loads(subprocess.check_output(
                [str(geo), "dijkstra"],
                input=json.dumps(p),
                text=True,
            ))
            mode_costs[mode] = dj.get("cost")
            if not (dj.get("ok") and abs(float(dj.get("cost", -1)) - 3.0) < 1e-9):
                modes_ok = False
        report["checks"].append({
            "dijkstra_modes": mode_costs, "ok": modes_ok})
        if not modes_ok:
            report["ok"] = False
        # Usage smoke for edge-fraction ALT bench (no graph → exit 2).
        bad = subprocess.run(
            [str(geo), "bench-edge-alt-mrgbin"],
            capture_output=True, text=True,
        )
        edge_alt_ok = (
            bad.returncode == 2
            and "bench-edge-alt-mrgbin" in (bad.stderr + bad.stdout)
        )
        report["checks"].append({
            "bench_edge_alt_usage": {"returncode": bad.returncode},
            "ok": edge_alt_ok,
        })
        if not edge_alt_ok:
            report["ok"] = False
        # Server usage mentions landmarks (no --graph → exit 2).
        srv = subprocess.run(
            [str(geo), "edge-route-bin-server"],
            capture_output=True, text=True,
        )
        srv_ok = (
            srv.returncode == 2
            and "--landmarks" in (srv.stderr + srv.stdout)
        )
        report["checks"].append({
            "edge_route_bin_server_landmarks": {"returncode": srv.returncode},
            "ok": srv_ok,
        })
        if not srv_ok:
            report["ok"] = False
        walt = subprocess.run(
            [str(geo), "write-alt-mrgbin"],
            capture_output=True, text=True,
        )
        walt_ok = (
            walt.returncode == 2
            and "write-alt-mrgbin" in (walt.stderr + walt.stdout)
        )
        report["checks"].append({
            "write_alt_mrgbin_usage": {"returncode": walt.returncode},
            "ok": walt_ok,
        })
        if not walt_ok:
            report["ok"] = False
        chp = json.loads(subprocess.check_output(
            [str(geo), "ch-parity"],
            input=json.dumps({
                "adj": [
                    [[1, 1.0]],
                    [[0, 1.0], [2, 1.0]],
                    [[1, 1.0], [3, 1.0]],
                    [[2, 1.0]],
                ],
                "pairs": [[0, 3], [3, 0]],
                "order": [1, 2, 0, 3],
            }),
            text=True,
        ))
        ch_ok = (
            chp.get("equal") == 2
            and chp.get("incomplete_ch") == 0
        )
        report["checks"].append({"ch_parity": chp, "ok": ch_ok})
        if not ch_ok:
            report["ok"] = False

    else:
        report["checks"].append({"bin": "meridian-geo", "skipped": True})

    acquire = None
    for p in (
        ROOT / "native/go/meridian-acquire/meridian-acquire.exe",
        ROOT / "native/go/meridian-acquire/meridian-acquire",
    ):
        if p.is_file():
            acquire = p
            break
    if acquire is None:
        # try go run
        try:
            out = subprocess.check_output(
                ["go", "run", ".", "version"],
                cwd=ROOT / "native/go/meridian-acquire",
                text=True,
            )
            data = json.loads(out)
            report["checks"].append({"bin": "meridian-acquire", "via": "go run", "ok": data.get("ok") is True})
            if not data.get("ok"):
                report["ok"] = False
        except Exception as e:
            report["checks"].append({"bin": "meridian-acquire", "skipped": True, "error": str(e)})
    else:
        try:
            out = subprocess.check_output(
                [str(acquire), "version"], text=True, stderr=subprocess.PIPE)
            data = json.loads(out)
            ops = data.get("ops") or []
            ops_ok = all(op in ops for op in (
                "publish", "check_url", "hash_file", "head_url",
                "verify_blob", "verify_blobs", "stat_blob", "has_blob",
                "purge_tmp", "list_blobs", "inventory_blobs",
                "list_zip_members"))
            report["checks"].append({
                "bin": str(acquire.relative_to(ROOT)),
                "ok": data.get("ok") is True and ops_ok,
                "ops": ops,
            })
            if not data.get("ok") or not ops_ok:
                report["ok"] = False
        except (subprocess.CalledProcessError, json.JSONDecodeError) as e:
            report["ok"] = False
            report["checks"].append({
                "bin": str(acquire.relative_to(ROOT)),
                "ok": False,
                "error": str(e),
                "hint": "rebuild with: go build -C native/go/meridian-acquire",
            })

    print(json.dumps(report, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
