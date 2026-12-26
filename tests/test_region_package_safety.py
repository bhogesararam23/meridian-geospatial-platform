"""Security & manifest verification tests for .mrregion packages (GEO-0015 / Workstreams F & N)."""
from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.region.package import (  # noqa: E402
    MANIFEST_NAME,
    PackageSecurityError,
    _summarize_manifest_metadata,
    extract_package_safe,
    verify_package,
)


def _make_pkg(path: Path, members: dict[str, bytes], manifest: dict) -> None:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in members.items():
            zf.writestr(name, data)
        zf.writestr(MANIFEST_NAME, json.dumps(manifest))


class RegionPackageSafetyTest(unittest.TestCase):
    def test_summarize_manifest_metadata_captures_lineage_and_licence(self):
        contents = [
            {
                "kind": "vector_tiles",
                "id": "nl-admin-webmerc",
                "release_key": "rel-nl-2026-01",
                "licence_domains": ["open"],
                "attribution": "Bestuurlijke Gebieden (BRK) © Kadaster / PDOK, CC BY 4.0.",
                "tile_count": 42,
                "min_zoom": 0,
                "max_zoom": 8,
            },
            {
                "kind": "raster_cog",
                "id": "nl-dem",
                "dataset_id": "cop-dem-glo-30",
                "licence_domains": ["open"],
                "attribution": "Copernicus DEM",
                "min_zoom": 4,
                "max_zoom": 10,
            },
        ]
        meta = _summarize_manifest_metadata(contents, "2026-12-21T00:00:00+00:00")
        self.assertEqual(meta["licence_summary"]["domains"], ["open"])
        self.assertEqual(len(meta["licence_summary"]["attributions"]), 2)
        self.assertEqual(meta["release_keys"], ["rel-nl-2026-01"])
        self.assertEqual(meta["dataset_inventory"], ["cop-dem-glo-30"])
        self.assertEqual(meta["coverage_summary"]["total_vector_tiles"], 42)
        self.assertEqual(meta["coverage_summary"]["min_zoom"], 0)
        self.assertEqual(meta["coverage_summary"]["max_zoom"], 10)
        self.assertEqual(meta["compatibility"]["format"], "mrregion-zip")

    def test_valid_package_verifies_and_extracts_safely(self):
        payload = b"PMTiles-demo-payload"
        sha = hashlib.sha256(payload).hexdigest()
        manifest = {
            "schema_version": "1.0",
            "subset": False,
            "kind": "mrregion",
            "region_id": "nl",
            "contents": [{
                "kind": "vector_tiles",
                "id": "nl-admin",
                "arcname": "vector/nl-admin.pmtiles",
                "sha256": sha,
                "size_bytes": len(payload),
            }],
        }
        with tempfile.TemporaryDirectory() as td:
            pkg = Path(td) / "nl.mrregion"
            _make_pkg(pkg, {"vector/nl-admin.pmtiles": payload}, manifest)
            v = verify_package(pkg)
            self.assertTrue(v["ok"], v)
            out = Path(td) / "extracted"
            res = extract_package_safe(pkg, out)
            self.assertTrue(res["ok"])
            self.assertEqual((out / "vector" / "nl-admin.pmtiles").read_bytes(), payload)

    def test_zip_slip_traversal_rejected(self):
        payload = b"evil"
        sha = hashlib.sha256(payload).hexdigest()
        manifest = {
            "schema_version": "1.0",
            "contents": [{
                "kind": "vector_tiles",
                "id": "evil",
                "arcname": "../escape.txt",
                "sha256": sha,
                "size_bytes": len(payload),
            }],
        }
        with tempfile.TemporaryDirectory() as td:
            pkg = Path(td) / "evil.mrregion"
            _make_pkg(pkg, {"../escape.txt": payload}, manifest)
            v = verify_package(pkg)
            self.assertFalse(v["ok"])
            with self.assertRaises(PackageSecurityError):
                extract_package_safe(pkg, Path(td) / "out", verify_first=False)

    def test_decompression_bomb_rejected(self):
        # 200 KiB highly compressible zeros; cap extraction at 32 KiB
        payload = b"\x00" * (200 * 1024)
        sha = hashlib.sha256(payload).hexdigest()
        manifest = {
            "schema_version": "1.0",
            "contents": [{
                "kind": "vector_tiles",
                "id": "bomb",
                "arcname": "vector/bomb.pmtiles",
                "sha256": sha,
                "size_bytes": len(payload),
            }],
        }
        with tempfile.TemporaryDirectory() as td:
            pkg = Path(td) / "bomb.mrregion"
            _make_pkg(pkg, {"vector/bomb.pmtiles": payload}, manifest)
            with self.assertRaises(PackageSecurityError):
                extract_package_safe(pkg, Path(td) / "out", max_total_bytes=32 * 1024)

    def test_deep_verify_closes_pmtiles_mmap_before_temp_cleanup(self):
        """Windows cannot delete a still-mapped PMTiles extract (WinError 32)."""
        src = ROOT / "renderer" / "fixtures" / "sample.pmtiles"
        payload = src.read_bytes()
        sha = hashlib.sha256(payload).hexdigest()
        manifest = {
            "schema_version": "2.0",
            "subset": True,
            "bounds": {"west": -180, "south": -85, "east": 180, "north": 85},
            "contents": [{
                "kind": "vector_tiles",
                "id": "sample",
                "arcname": "vector/sample.pmtiles",
                "sha256": sha,
                "size_bytes": len(payload),
                "subset": True,
                "tile_count": 5,
                "min_zoom": 0,
                "max_zoom": 1,
            }],
        }
        with tempfile.TemporaryDirectory() as td:
            pkg = Path(td) / "sample.mrregion"
            _make_pkg(pkg, {"vector/sample.pmtiles": payload}, manifest)
            v = verify_package(pkg, deep=True)
            self.assertTrue(v["ok"], v["errors"])
            # If the mmap is still open, Windows refuses to remove the
            # extracted member when this TemporaryDirectory exits.
            leftover = Path(td) / "after-verify.txt"
            leftover.write_text("ok", encoding="utf-8")
            self.assertTrue(leftover.is_file())


if __name__ == "__main__":
    unittest.main()
