#!/usr/bin/env python3
"""Compare two PMTiles archives tile-by-tile (bytes + optional decode).

Does not activate tilesets. Writes a JSON report. Used for spool 1.3
rebuild verification against a fresh direct build or the active archive.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def _open_reader(path: Path):
    from pmtiles.reader import Reader, MmapSource, all_tiles

    f = open(path, "rb")
    src = MmapSource(f)
    reader = Reader(src)
    # Keep file handle alive on the reader via closure capture.
    return reader, f, lambda: all_tiles(src)


def _maybe_gunzip(data: bytes) -> bytes:
    if len(data) >= 2 and data[0] == 0x1F and data[1] == 0x8B:
        return gzip.decompress(data)
    return data


def _jsonable(obj):
    if isinstance(obj, dict):
        return {str(k): _jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_jsonable(v) for v in obj]
    if isinstance(obj, (str, int, float, bool)) or obj is None:
        return obj
    return str(obj)


def compare(a_path: Path, b_path: Path, *, decode: bool = False,
            max_diff_samples: int = 20) -> dict:
    ra, fa, tiles_a = _open_reader(a_path)
    rb, fb, tiles_b = _open_reader(b_path)
    try:
        header_a = dict(ra.header())
        header_b = dict(rb.header())
        ha = hashlib.sha256(a_path.read_bytes()).hexdigest()
        hb = hashlib.sha256(b_path.read_bytes()).hexdigest()
        map_a = {(z, x, y): data for (z, x, y), data in tiles_a()}
        map_b = {(z, x, y): data for (z, x, y), data in tiles_b()}
    finally:
        fa.close()
        fb.close()
    keys_a, keys_b = set(map_a), set(map_b)
    only_a = sorted(keys_a - keys_b)
    only_b = sorted(keys_b - keys_a)
    common = keys_a & keys_b
    byte_mismatch = []
    decode_mismatch = []
    for key in sorted(common):
        da, db = map_a[key], map_b[key]
        if da != db:
            byte_mismatch.append(key)
            if decode and len(decode_mismatch) < max_diff_samples:
                try:
                    import mapbox_vector_tile as mvt
                    ga = mvt.decode(_maybe_gunzip(da))
                    gb = mvt.decode(_maybe_gunzip(db))
                    if ga != gb:
                        decode_mismatch.append({
                            "zxy": list(key),
                            "note": "decoded layers differ",
                        })
                except Exception as exc:  # noqa: BLE001
                    decode_mismatch.append({
                        "zxy": list(key),
                        "note": f"decode error: {type(exc).__name__}",
                    })
    report = {
        "a": {"path": str(a_path), "sha256": ha, "tiles": len(map_a)},
        "b": {"path": str(b_path), "sha256": hb, "tiles": len(map_b)},
        "archive_bytes_equal": ha == hb,
        "tile_count_equal": len(map_a) == len(map_b),
        "only_in_a": len(only_a),
        "only_in_b": len(only_b),
        "common_tiles": len(common),
        "compressed_payload_mismatches": len(byte_mismatch),
        "sample_mismatches": [list(k) for k in byte_mismatch[:max_diff_samples]],
        "decode_checked": decode,
        "decode_mismatches": len(decode_mismatch),
        "decode_mismatch_samples": decode_mismatch[:max_diff_samples],
        "header_a": _jsonable(header_a),
        "header_b": _jsonable(header_b),
    }
    report["byte_identical_tiles"] = (
        not only_a and not only_b and not byte_mismatch)
    return report


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("a", type=Path)
    ap.add_argument("b", type=Path)
    ap.add_argument("--decode", action="store_true")
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()
    report = compare(args.a, args.b, decode=args.decode)
    text = json.dumps(report, indent=2)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text + "\n", encoding="utf-8")
    print(json.dumps({
        "archive_bytes_equal": report["archive_bytes_equal"],
        "byte_identical_tiles": report["byte_identical_tiles"],
        "compressed_payload_mismatches": report["compressed_payload_mismatches"],
        "decode_mismatches": report["decode_mismatches"],
        "a_tiles": report["a"]["tiles"],
        "b_tiles": report["b"]["tiles"],
    }, indent=2))
    return 0 if report["byte_identical_tiles"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
