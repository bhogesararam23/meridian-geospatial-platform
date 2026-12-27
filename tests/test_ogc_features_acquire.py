"""Offline + security tests for OGC API Features streaming acquisition (#GEO-0015 / Workstream B)."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
import urllib.error
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.acquire.downloader import DownloadTooLarge  # noqa: E402
from meridian.acquire.ogc_features import (  # noqa: E402
    CANONICAL_OGC_CRS_URI,
    OgcAcquisitionError,
    _build_collection_items_url,
    acquire_ogc_collection,
)
from meridian.acquire.policy import PolicyDenied  # noqa: E402
from meridian.acquire.urlsafety import UrlSafetyError  # noqa: E402
from meridian.archive.store import ArchiveStore  # noqa: E402
from meridian.extract.adapters import extract_geojson  # noqa: E402

def public_resolver(host, port):
    return ["93.184.216.34"]


PUBLIC_RESOLVER = public_resolver


class _BytesStream:
    def __init__(self, data: bytes):
        self._data = data

    def read(self, n: int = -1) -> bytes:
        if not self._data:
            return b""
        if n < 0:
            out, self._data = self._data, b""
            return out
        out, self._data = self._data[:n], self._data[n:]
        return out

    def close(self) -> None:
        pass


class OgcFeaturesAcquireTest(unittest.TestCase):
    def setUp(self):
        self.pdok_card = json.loads(
            (ROOT / "source-manifests/datasets/pdok-bestuurlijke-gebieden.json")
            .read_text(encoding="utf-8")
        )

    def test_paginated_acquisition_archives_snapshot_and_extracts(self):
        endpoint = "https://api.pdok.nl/kadaster/brk-bestuurlijke-gebieden/ogc/v1"
        p1_url = _build_collection_items_url(
            endpoint, "provinciegebied", limit=2)
        p2_url = p1_url + "&cursor=page2"
        page1 = {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "id": "PV20",
                    "properties": {"naam": "Groningen", "code": "PV20"},
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [[[6.4, 53.1], [6.9, 53.1], [6.9, 53.4], [6.4, 53.4], [6.4, 53.1]]],
                    },
                },
                {
                    "type": "Feature",
                    "id": "PV21",
                    "properties": {"naam": "Fryslân", "code": "PV21"},
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [[[5.4, 52.8], [6.2, 52.8], [6.2, 53.3], [5.4, 53.3], [5.4, 52.8]]],
                    },
                },
            ],
            "links": [{"rel": "next", "href": p2_url}],
        }
        page2 = {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "id": "PV26",
                    "properties": {"naam": "Utrecht", "code": "PV26"},
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [[[4.8, 51.9], [5.5, 51.9], [5.5, 52.3], [4.8, 52.3], [4.8, 51.9]]],
                    },
                },
            ],
            "links": [],
        }
        pages = {
            p1_url: json.dumps(page1).encode("utf-8"),
            p2_url: json.dumps(page2).encode("utf-8"),
        }

        def opener(url, timeout):
            return _BytesStream(pages[url]), {"Content-Type": "application/geo+json"}

        with tempfile.TemporaryDirectory() as td:
            store = ArchiveStore(td)
            ckpt = Path(td) / "ckpt.json"
            manifest = acquire_ogc_collection(
                "pdok-bestuurlijke-gebieden",
                "provinciegebied",
                store,
                card=self.pdok_card,
                limit=2,
                opener=opener,
                resolver=PUBLIC_RESOLVER,
                checkpoint_path=ckpt,
            )
            self.assertEqual(manifest["pages_fetched"], 2)
            self.assertEqual(manifest["feature_count"], 3)
            self.assertEqual(manifest["licence_spdx"], "CC-BY-4.0")
            self.assertEqual(manifest["endpoint_binding"],
                             "card_declared_download_url")
            self.assertEqual(manifest["requested_crs"], CANONICAL_OGC_CRS_URI)
            self.assertIn("crs=", manifest["source_url"])
            self.assertEqual(len(manifest["page_hashes"]), 2)
            self.assertTrue(ckpt.exists())
            self.assertEqual(json.loads(ckpt.read_text(encoding="utf-8"))["next_url"], None)

            # Reproducible extraction through Meridian's real GeoJSON extractor
            blob_path = store.blob_path(manifest["blob"]["sha256"])
            extracted, quarantined = extract_geojson(blob_path.read_text(encoding="utf-8"))
            self.assertEqual(len(quarantined), 0)
            self.assertEqual(len(extracted), 3)
            self.assertEqual(extracted[0].attributes["naam"], "Groningen")

    def test_policy_gate_blocks_quarantined_and_osm_before_network(self):
        osm_card = json.loads(
            (ROOT / "source-manifests/datasets/osm-planet.json").read_text(encoding="utf-8")
        )
        called = []

        def boom_opener(url, timeout):
            called.append(url)
            raise AssertionError("network must not be touched")

        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(PolicyDenied):
                acquire_ogc_collection(
                    "osm-planet", "roads", ArchiveStore(td),
                    card=osm_card, api_endpoint="https://example.com/ogc",
                    opener=boom_opener, resolver=PUBLIC_RESOLVER,
                )
        self.assertEqual(called, [])

    def test_next_link_ssrf_to_private_ip_is_blocked(self):
        poisoned = {
            "type": "FeatureCollection",
            "features": [],
            "links": [{"rel": "next", "href": "https://127.0.0.1/internal/secret"}],
        }

        def opener(url, timeout):
            return _BytesStream(json.dumps(poisoned).encode()), {"Content-Type": "application/json"}

        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(UrlSafetyError):
                acquire_ogc_collection(
                    "pdok-bestuurlijke-gebieden", "provinciegebied", ArchiveStore(td),
                    card=self.pdok_card, limit=10,
                    opener=opener, resolver=PUBLIC_RESOLVER,
                )

    def test_total_byte_cap_and_pagination_loop_rejected(self):
        p1_url = (
            "https://api.pdok.nl/kadaster/brk-bestuurlijke-gebieden/ogc/v1/"
            "collections/provinciegebied/items?f=json&limit=10"
        )
        loop_body = json.dumps({
            "type": "FeatureCollection",
            "features": [],
            "links": [{"rel": "next", "href": p1_url}],
        }).encode()

        def opener(url, timeout):
            return _BytesStream(loop_body), {"Content-Type": "application/json"}

        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(OgcAcquisitionError):
                acquire_ogc_collection(
                    "pdok-bestuurlijke-gebieden", "provinciegebied", ArchiveStore(td),
                    card=self.pdok_card, limit=10,
                    opener=opener, resolver=PUBLIC_RESOLVER,
                )
            with self.assertRaises(DownloadTooLarge):
                acquire_ogc_collection(
                    "pdok-bestuurlijke-gebieden", "provinciegebied", ArchiveStore(td),
                    card=self.pdok_card, limit=10,
                    max_total_bytes=10,
                    opener=opener, resolver=PUBLIC_RESOLVER,
                )

    def test_transient_error_retries_and_succeeds(self):
        attempts = {"n": 0}
        ok_body = json.dumps({"type": "FeatureCollection", "features": [], "links": []}).encode()

        def flaky_opener(url, timeout):
            attempts["n"] += 1
            if attempts["n"] == 1:
                raise urllib.error.URLError("transient reset")
            return _BytesStream(ok_body), {"Content-Type": "application/json"}

        with tempfile.TemporaryDirectory() as td:
            m = acquire_ogc_collection(
                "pdok-bestuurlijke-gebieden", "provinciegebied", ArchiveStore(td),
                card=self.pdok_card, limit=10,
                retries=2, sleep_fn=lambda _: None,
                opener=flaky_opener, resolver=PUBLIC_RESOLVER,
            )
            self.assertEqual(attempts["n"], 2)
            self.assertEqual(m["pages_fetched"], 1)

    def test_endpoint_not_declared_in_card_is_refused_before_network(self):
        # review #195 / I4-1: an operator-named endpoint must not inherit the
        # card's licence identity.
        called = []

        def boom_opener(url, timeout):
            called.append(url)
            raise AssertionError("network must not be touched")

        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(OgcAcquisitionError) as cm:
                acquire_ogc_collection(
                    "pdok-bestuurlijke-gebieden", "provinciegebied",
                    ArchiveStore(td), card=self.pdok_card,
                    api_endpoint="https://evil.example.com/ogc", limit=10,
                    opener=boom_opener, resolver=PUBLIC_RESOLVER,
                )
        self.assertIn("not declared", str(cm.exception))
        self.assertEqual(called, [])

    def test_collection_not_declared_in_card_is_refused(self):
        # same host/path family but a collection the card does not declare
        called = []

        def boom_opener(url, timeout):
            called.append(url)
            raise AssertionError("network must not be touched")

        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(OgcAcquisitionError):
                acquire_ogc_collection(
                    "pdok-bestuurlijke-gebieden", "onbekende-collectie",
                    ArchiveStore(td), card=self.pdok_card, limit=10,
                    opener=boom_opener, resolver=PUBLIC_RESOLVER,
                )
        self.assertEqual(called, [])

    def test_unbound_endpoint_requires_explicit_override_and_is_recorded(self):
        body = json.dumps({"type": "FeatureCollection",
                           "features": [], "links": []}).encode()

        def opener(url, timeout):
            return _BytesStream(body), {"Content-Type": "application/json"}

        with tempfile.TemporaryDirectory() as td:
            m = acquire_ogc_collection(
                "pdok-bestuurlijke-gebieden", "provinciegebied",
                ArchiveStore(td), card=self.pdok_card,
                api_endpoint="https://tiles.example.com/ogc", limit=10,
                allow_unbound_endpoint=True,
                opener=opener, resolver=PUBLIC_RESOLVER,
            )
            self.assertEqual(m["endpoint_binding"], "unbound_operator_override")
            self.assertIn("https://api.pdok.nl/",
                          m["declared_access_urls"][0])

    def test_fetch_bytes_pinned_unpacks_three_tuple(self):
        """Regression for downloader._fetch_bytes_pinned unpacking _open_pinned 3-tuple."""
        from unittest import mock
        from meridian.acquire import downloader

        class _FakeConn:
            closed = False

            def close(self):
                self.closed = True

        class _FakeResp:
            status = 200

            def getheaders(self):
                return [("Content-Type", "application/json")]

            def read(self, n=-1):
                if getattr(self, "_done", False):
                    return b""
                self._done = True
                return b'{"ok":true}'

        fake_conn = _FakeConn()
        with mock.patch.object(
            downloader, "_open_pinned", return_value=(fake_conn, _FakeResp(), "93.184.216.34")
        ):
            data = downloader.fetch_bytes(
                "https://example.com/test",
                resolver=PUBLIC_RESOLVER,
                max_bytes=1024,
            )
        self.assertEqual(data, b'{"ok":true}')
        self.assertTrue(fake_conn.closed)

    def test_landgebied_url_is_declared_on_the_card(self):
        from meridian.acquire.ogc_features import endpoint_binding_status
        mixed = {
            "access": {
                "api_endpoint": "https://api.pdok.nl/kadaster/bgt/ogc/v1",
                "download_urls": [{
                    "url": "https://api.pdok.nl/lv/bgt/latest/atom/downloads/DATA.zip",
                    "format": "CityGML/XML zip",
                }],
            }
        }
        self.assertEqual(
            endpoint_binding_status(
                mixed,
                "https://api.pdok.nl/kadaster/bgt/ogc/v1/collections/pand/items?f=json"),
            "card_declared_api_endpoint")
        self.assertIsNone(endpoint_binding_status(
            mixed, "https://example.invalid/collections/pand/items"))
        self.assertIsNone(endpoint_binding_status(
            mixed,
            "https://api.pdok.nl/lv/bgt/latest/atom/collections/pand/items"))
        url = (
            "https://api.pdok.nl/kadaster/brk-bestuurlijke-gebieden/ogc/v1/"
            "collections/landgebied/items?f=json&limit=100"
        )
        self.assertEqual(
            endpoint_binding_status(self.pdok_card, url),
            "card_declared_download_url",
        )
        self.assertIsNone(endpoint_binding_status(
            self.pdok_card,
            "https://api.pdok.nl/kadaster/brk-bestuurlijke-gebieden/ogc/v1/"
            "collections/undeclared/items?f=json"))

    def test_cli_exposes_acquire_ogc(self):
        from meridian.cli import main
        with self.assertRaises(SystemExit) as raised:
            main(["acquire-ogc", "--help"])
        self.assertEqual(raised.exception.code, 0)

    def test_pipeline_ogc_acquire_returns_extract_stage_shape(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from meridian.pipeline.stages import _acquire_ogc

        sha = "a" * 64
        manifest = {
            "blob": {"sha256": sha, "size_bytes": 12},
            "feature_count": 3,
            "collection_id": "provinciegebied",
        }
        ctx = SimpleNamespace(input={
            "dataset_id": "pdok-bestuurlijke-gebieden",
            "ogc_collection": "provinciegebied",
        })
        with tempfile.TemporaryDirectory() as td:
            store = ArchiveStore(td)
            with patch(
                "meridian.acquire.ogc_features.acquire_ogc_collection",
                return_value=manifest,
            ):
                out = _acquire_ogc(ctx, store, self.pdok_card)
        self.assertEqual(out["snapshot_sha256"], sha)
        self.assertEqual(out["feature_count"], 3)
        self.assertEqual(out["archive_path"], str(store.blob_path(sha)))
        self.assertEqual(out["ogc_collection"], "provinciegebied")

    def test_acquire_requests_explicit_crs84(self):
        seen = []
        body = json.dumps({
            "type": "FeatureCollection",
            "features": [{
                "type": "Feature",
                "id": "PV20",
                "properties": {"naam": "Groningen"},
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [[[6.4, 53.1], [6.9, 53.1], [6.9, 53.4],
                                     [6.4, 53.4], [6.4, 53.1]]],
                },
            }],
            "links": [],
        }).encode()

        def opener(url, timeout):
            seen.append(url)
            return _BytesStream(body), {"Content-Type": "application/geo+json"}

        with tempfile.TemporaryDirectory() as td:
            acquire_ogc_collection(
                "pdok-bestuurlijke-gebieden", "provinciegebied",
                ArchiveStore(td), card=self.pdok_card, limit=1,
                opener=opener, resolver=PUBLIC_RESOLVER,
            )
        self.assertEqual(len(seen), 1)
        qs = urllib.parse.parse_qs(urllib.parse.urlsplit(seen[0]).query)
        self.assertEqual(qs.get("crs"), [CANONICAL_OGC_CRS_URI])

    def test_projected_rd_coordinates_are_refused(self):
        # Live PDOK BGT `pand` sample requested with EPSG:28992 returned
        # RD metres near (157485.357, 368392.382) and no GeoJSON crs member.
        body = json.dumps({
            "type": "FeatureCollection",
            "features": [{
                "type": "Feature",
                "id": "896f9972-4800-5c64-a356-40fd5ff5807c",
                "properties": {"lokaal_id": "G0858.0000b367299f47c9b4b5235d3dd44937"},
                "geometry": {
                    "type": "MultiPolygon",
                    "coordinates": [[[[157485.357, 368392.382],
                                      [157485.5, 368390.959],
                                      [157483.143, 368390.722],
                                      [157485.357, 368392.382]]]],
                },
            }],
            "links": [],
        }).encode()

        def opener(url, timeout):
            return _BytesStream(body), {"Content-Type": "application/geo+json"}

        with tempfile.TemporaryDirectory() as td:
            store = ArchiveStore(td)
            with self.assertRaises(OgcAcquisitionError) as cm:
                acquire_ogc_collection(
                    "pdok-bestuurlijke-gebieden", "provinciegebied",
                    store, card=self.pdok_card, limit=1,
                    opener=opener, resolver=PUBLIC_RESOLVER,
                )
            self.assertIn("non-lon/lat", str(cm.exception))
            self.assertIn("EPSG:28992", str(cm.exception))
            sha_root = Path(td) / "blobs" / "sha256"
            stored = [p for p in sha_root.rglob("*") if p.is_file()]
            self.assertEqual(stored, [])

    def test_next_link_without_crs_is_pinned_to_crs84(self):
        endpoint = "https://api.pdok.nl/kadaster/brk-bestuurlijke-gebieden/ogc/v1"
        p1_url = _build_collection_items_url(
            endpoint, "provinciegebied", limit=1)
        bare_next = (
            "https://api.pdok.nl/kadaster/brk-bestuurlijke-gebieden/ogc/v1/"
            "collections/provinciegebied/items?f=json&limit=1&cursor=page2"
        )
        page1 = {
            "type": "FeatureCollection",
            "features": [],
            "links": [{"rel": "next", "href": bare_next}],
        }
        page2 = {"type": "FeatureCollection", "features": [], "links": []}
        seen = []

        def opener(url, timeout):
            seen.append(url)
            payload = page1 if "cursor=page2" not in url else page2
            return _BytesStream(json.dumps(payload).encode()), {
                "Content-Type": "application/json"}

        with tempfile.TemporaryDirectory() as td:
            manifest = acquire_ogc_collection(
                "pdok-bestuurlijke-gebieden", "provinciegebied",
                ArchiveStore(td), card=self.pdok_card, limit=1,
                opener=opener, resolver=PUBLIC_RESOLVER,
            )
        self.assertEqual(manifest["pages_fetched"], 2)
        self.assertEqual(seen[0], p1_url)
        qs = urllib.parse.parse_qs(urllib.parse.urlsplit(seen[1]).query)
        self.assertEqual(qs.get("crs"), [CANONICAL_OGC_CRS_URI])
        self.assertEqual(qs.get("cursor"), ["page2"])


if __name__ == "__main__":
    unittest.main()
