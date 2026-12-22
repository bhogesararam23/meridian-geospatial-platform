#!/usr/bin/env python3
"""Issue #29: raster ingest must use acquire policy + SSRF + source snapshots.

Offline: injected opener/resolver; no network; no PostGIS required for gate tests.
"""
from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_origin

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.acquire.policy import PolicyDenied  # noqa: E402
from meridian.acquire.urlsafety import UrlSafetyError  # noqa: E402
from meridian.archive.store import ArchiveStore  # noqa: E402
from meridian.raster.service import (  # noqa: E402
    RasterError,
    admit_raster_source,
    resolve_raster_rights,
)


def public_resolver(host, port):
    return ["93.184.216.34"]


PUBLIC_RESOLVER = public_resolver


def make_card(**over):
    card = {
        "schema_version": "1.0",
        "dataset_id": "raster-test-ds",
        "provider_id": "test-prov",
        "title": "T",
        "category": "elevation",
        "coverage": {"type": "global"},
        "access": {
            "landing_page": "https://example.com/ds",
            "download_urls": [{"url": "https://example.com/a.tif",
                               "format": "tif", "access": "direct"}],
            "formats": ["tif"],
            "access_mechanism": "direct_download",
            "auth_required": "none",
            "availability": "available",
        },
        "licence": {
            "name": "CC0", "spdx_id": "CC0-1.0",
            "licence_url": "https://creativecommons.org/publicdomain/zero/1.0/",
            "scope": "dataset",
            "attribution": "Test attribution",
            "permissions": {"redistribution": "yes", "modification": "yes",
                            "commercial_use": "yes", "share_alike": "no"},
            "database_rights": "none_identified",
            "restrictions": [],
            "verification": {"status": "verified", "method": "t",
                             "evaluated_at": "2026-12-02"},
        },
        "licence_domain": "open",
        "evaluation_status": "verified",
        "admission_status": "accepted",
        "evidence": [{"url": "https://example.com/lic", "supports": ["licence"],
                      "checked_at": "2026-12-02", "result": "ok"}],
    }
    card.update(over)
    return card


def write_card(datasets_dir: Path, card: dict) -> Path:
    datasets_dir.mkdir(parents=True, exist_ok=True)
    p = datasets_dir / f"{card['dataset_id']}.json"
    p.write_text(json.dumps(card), encoding="utf-8")
    return p


def write_geotiff(path: Path) -> Path:
    h, w = 16, 16
    data = np.arange(h * w, dtype="float32").reshape(h, w)
    transform = from_origin(-122.5, 37.8, 0.01, 0.01)
    profile = dict(driver="GTiff", height=h, width=w, count=1,
                   dtype="float32", crs="EPSG:4326", transform=transform,
                   nodata=-9999.0, tiled=True, blockxsize=16, blockysize=16,
                   compress="deflate")
    with rasterio.open(path, "w", **profile) as ds:
        ds.write(data, 1)
    return path


class FakeStream:
    def __init__(self, data: bytes, status: int = 200):
        self._buf = io.BytesIO(data)
        self.status = status

    def read(self, n=-1):
        return self._buf.read(n)

    def close(self):
        pass


def fake_opener(data: bytes):
    def opener(url, timeout):
        return FakeStream(data), {"Content-Type": "image/tiff",
                                  "Content-Length": str(len(data))}
    return opener


class ResolveRightsTests(unittest.TestCase):
    def test_defaults_to_card_domain_and_attribution(self):
        card = make_card()
        rights = resolve_raster_rights(card, licence_domains=None,
                                       attribution=None)
        self.assertEqual(rights["licence_domains"], ["open"])
        self.assertEqual(rights["attribution"], "Test attribution")

    def test_widened_licence_domain_refused(self):
        card = make_card(licence_domain="sharealike")
        with self.assertRaises(RasterError) as cm:
            resolve_raster_rights(card, licence_domains=["open"],
                                  attribution=None)
        self.assertIn("widen", str(cm.exception).lower())

    def test_caller_may_narrow_to_empty(self):
        card = make_card()
        rights = resolve_raster_rights(card, licence_domains=[],
                                       attribution=None)
        self.assertEqual(rights["licence_domains"], [])


class QuarantinedGateTests(unittest.TestCase):
    def test_quarantined_dataset_refused_before_archive(self):
        from meridian.acquire.engine import load_card
        from meridian.acquire.policy import require_eligible
        from meridian.raster.service import RasterService

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            ds = root / "datasets"
            arc = root / "archive"
            write_card(ds, make_card(admission_status="quarantined"))
            tif = write_geotiff(root / "a.tif")
            # Gate helpers refuse before any blob is written.
            card = load_card(ds, "raster-test-ds")
            with self.assertRaises(PolicyDenied):
                require_eligible(card)
            store = ArchiveStore(arc)
            with self.assertRaises(RasterError) as cm:
                RasterService(conn=None, actor="t").ingest(
                    str(tif), dataset_id="raster-test-ds",
                    asset_key="k/v1", datasets_dir=ds, archive_root=arc)
            self.assertIn("admission_status", str(cm.exception))
            self.assertEqual(list(store.list_blobs()["listing"]), [])


class SsrfGateTests(unittest.TestCase):
    def test_link_local_metadata_url_refused(self):
        with tempfile.TemporaryDirectory() as td:
            arc = ArchiveStore(Path(td) / "arc")
            with self.assertRaises(UrlSafetyError):
                admit_raster_source(
                    "http://169.254.169.254/x.tif",
                    dataset_id="raster-test-ds",
                    archive=arc,
                    allow_http=True,
                    resolver=PUBLIC_RESOLVER)

    def test_vsicurl_unvalidated_url_refused_or_routed_safely(self):
        """Raw /vsicurl/ must not bypass urlsafety."""
        with tempfile.TemporaryDirectory() as td:
            arc = ArchiveStore(Path(td) / "arc")
            with self.assertRaises((UrlSafetyError, RasterError)):
                admit_raster_source(
                    "/vsicurl/http://169.254.169.254/x.tif",
                    dataset_id="raster-test-ds",
                    archive=arc,
                    allow_http=True,
                    resolver=PUBLIC_RESOLVER)


class SnapshotArchiveTests(unittest.TestCase):
    def test_local_source_archived_with_sha256(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            tif = write_geotiff(root / "a.tif")
            arc = ArchiveStore(root / "arc")
            snap = admit_raster_source(
                str(tif), dataset_id="raster-test-ds", archive=arc)
            self.assertEqual(len(snap["sha256"]), 64)
            self.assertTrue(Path(snap["path"]).is_file())
            self.assertEqual(Path(snap["path"]).read_bytes(), tif.read_bytes())
            self.assertTrue(arc.has(snap["sha256"]))

    def test_remote_source_uses_injected_opener_into_archive(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            tif = write_geotiff(root / "a.tif")
            data = tif.read_bytes()
            arc = ArchiveStore(root / "arc")
            snap = admit_raster_source(
                "https://example.com/a.tif",
                dataset_id="raster-test-ds",
                archive=arc,
                opener=fake_opener(data),
                resolver=PUBLIC_RESOLVER)
            self.assertEqual(snap["sha256"],
                             __import__("hashlib").sha256(data).hexdigest())
            self.assertTrue(Path(snap["path"]).is_file())


if __name__ == "__main__":
    unittest.main()
