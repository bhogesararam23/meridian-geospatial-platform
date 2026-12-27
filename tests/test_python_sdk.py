"""GEO-0011 M9-L: Python SDK — contract against a fake transport, real local
HTTP servers (redirect handling), TS-SDK parity, OpenAPI coverage, and the real
gateway app."""
import hashlib
import http.server
import importlib
import io
import json
import re
import sys
import tempfile
import threading
import unittest
import urllib.parse
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "sdks" / "python"))
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from meridian_client import (MeridianChecksumError, MeridianClient,  # noqa: E402
                             MeridianError, MeridianTimeoutError)

KEY = "mrk_d_TESTKEYTESTKEYTESTKEYTESTKEYTESTKEY12"


class Fake:
    """Scripted transport: list of (status, headers, body-bytes | Exception)."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []

    def __call__(self, method, url, headers, body, timeout):
        self.calls.append({"method": method, "url": url, "headers": dict(headers),
                           "body": body, "timeout": timeout})
        status, h, b = self.responses.pop(0) if len(self.responses) > 1 else self.responses[0]
        if isinstance(b, Exception):
            raise b
        return status, {k.lower(): v for k, v in h.items()}, io.BytesIO(
            b if isinstance(b, bytes) else json.dumps(b).encode())


def client(fake, **kw):
    sleeps = []
    c = MeridianClient("https://api.example.test/", KEY, transport=fake,
                       sleep=sleeps.append, **kw)
    c.sleeps = sleeps
    return c


class RequestContract(unittest.TestCase):
    def test_get_params_headers_and_none_dropped(self):
        f = Fake((200, {}, {"results": []}))
        c = client(f)
        self.assertEqual(c.search("Zürich", country="CH", limit=5, region=None), {"results": []})
        call = f.calls[0]
        self.assertEqual(call["method"], "GET")
        self.assertEqual(call["headers"]["Authorization"], f"Bearer {KEY}")
        u = call["url"]
        self.assertTrue(u.startswith("https://api.example.test/v1/search?"))
        self.assertIn("q=Z%C3%BCrich", u)
        self.assertIn("country=CH", u)
        self.assertNotIn("region", u)
        self.assertNotIn(KEY, u, "the API key must never appear in a URL")

    def test_post_json_body_and_alternatives(self):
        f = Fake((200, {}, {"legs": []}))
        client(f).route([(8.5, 47.3), [8.6, 47.4]], profile="car", alternatives=2)
        call = f.calls[0]
        self.assertEqual(call["method"], "POST")
        self.assertEqual(call["headers"]["Content-Type"], "application/json")
        self.assertEqual(json.loads(call["body"]),
                         {"coordinates": [[8.5, 47.3], [8.6, 47.4]], "profile": "car", "alternatives": 2})

    def test_path_segments_are_encoded(self):
        f = Fake((200, {}, {}))
        c = client(f)
        c.region_package("a/b c")
        self.assertIn("/v1/data/regions/a%2Fb%20c", f.calls[0]["url"])
        self.assertIn("/styles/x%2F..%2Fy", (c.style("x/../y"), f.calls[-1]["url"])[1])

    def test_path_traversal_and_reserved_chars_are_encoded(self):
        """Caller-supplied ids must not rewrite the request path (#36)."""
        f = Fake((200, {}, {}))
        c = client(f)
        def quote_id(s):
            return urllib.parse.quote(s, safe="")

        q = quote_id

        c.release("../admin/keys")
        self.assertIn(f"/v1/data/releases/{q('../admin/keys')}", f.calls[-1]["url"])
        self.assertNotIn("/v1/data/admin/", f.calls[-1]["url"])

        c.style("../../usage")
        self.assertIn(f"/v1/styles/{q('../../usage')}", f.calls[-1]["url"])
        self.assertNotIn("/usage", urllib.parse.urlparse(f.calls[-1]["url"]).path)

        c.release("a b/c?x=1#f")
        path = urllib.parse.urlparse(f.calls[-1]["url"]).path
        self.assertEqual(path, f"/v1/data/releases/{q('a b/c?x=1#f')}")
        self.assertNotIn("?", path)
        self.assertNotIn("#", path)

        with tempfile.TemporaryDirectory() as td:
            dest = str(Path(td) / "art.bin")
            c.download_artifact("x/../../y", dest)
            self.assertIn(f"/v1/data/artifacts/{q('x/../../y')}", f.calls[-1]["url"])
            self.assertNotIn("/v1/data/y", urllib.parse.urlparse(f.calls[-1]["url"]).path)

        tile = c.raster_tile_url("../t", 1, 2, 3)
        self.assertIn(f"/v1/raster/tilesets/{q('../t')}/1/2/3.png", tile)

    def test_repr_does_not_leak_key(self):
        self.assertNotIn(KEY, repr(client(Fake((200, {}, {})))))

    def test_invalid_construction(self):
        for base in ("ftp://x", "not a url", ""):
            with self.assertRaises(ValueError):
                MeridianClient(base, KEY)
        with self.assertRaises(ValueError):
            MeridianClient("https://x.test", "")


class ErrorsAndRetries(unittest.TestCase):
    def test_error_body_parsed(self):
        f = Fake((403, {}, {"error": {"code": "forbidden", "message": "scope", "request_id": "r1"}}))
        with self.assertRaises(MeridianError) as cm:
            client(f).coverage()
        e = cm.exception
        self.assertEqual((e.status, e.code, e.message, e.request_id), (403, "forbidden", "scope", "r1"))

    def test_catalogue_404_envelope(self):
        f = Fake((404, {}, {"error": {
            "code": "not_found", "message": "release not found",
            "request_id": "rid-9"}}))
        with self.assertRaises(MeridianError) as cm:
            client(f).release("nope")
        e = cm.exception
        self.assertEqual(
            (e.status, e.code, e.message, e.request_id),
            (404, "not_found", "release not found", "rid-9"))

    def test_non_json_error_and_header_request_id(self):
        f = Fake((502, {"X-Request-Id": "hdr"}, b"<html>bad gateway</html>"))
        with self.assertRaises(MeridianError) as cm:
            client(f).coverage()
        self.assertEqual((cm.exception.code, cm.exception.request_id), ("http_error", "hdr"))
        self.assertIn("bad gateway", cm.exception.message)

    def test_get_retries_429_then_succeeds_with_backoff(self):
        f = Fake((429, {}, {}), (503, {}, {}), (200, {}, {"ok": True}))
        c = client(f, retries=2, retry_delay=0.5)
        self.assertEqual(c.freshness(), {"ok": True})
        self.assertEqual(len(f.calls), 3)
        self.assertEqual(c.sleeps, [0.5, 1.0])

    def test_retry_after_is_honoured_and_capped(self):
        f = Fake((429, {"Retry-After": "3"}, {}), (429, {"Retry-After": "9999"}, {}), (200, {}, {}))
        c = client(f, retries=2)
        c.freshness()
        self.assertEqual(c.sleeps, [3.0, 30.0])

    def test_gives_up_after_retries(self):
        f = Fake((503, {}, {"error": {"code": "unavailable", "message": "x"}}))
        c = client(f, retries=2)
        with self.assertRaises(MeridianError) as cm:
            c.freshness()
        self.assertEqual(cm.exception.status, 503)
        self.assertEqual(len(f.calls), 3)

    def test_post_is_never_retried(self):
        f = Fake((503, {}, {}), (200, {}, {}))
        with self.assertRaises(MeridianError):
            client(f).route([[0, 0], [1, 1]])
        self.assertEqual(len(f.calls), 1)

    def test_4xx_not_retried(self):
        f = Fake((404, {}, {"error": {"code": "not_found", "message": "n"}}), (200, {}, {}))
        with self.assertRaises(MeridianError):
            client(f).release("nope")
        self.assertEqual(len(f.calls), 1)

    def test_timeout_propagates(self):
        with self.assertRaises(MeridianTimeoutError):
            client(Fake((0, {}, MeridianTimeoutError(1.0)))).freshness()


class ReadTimeouts(unittest.TestCase):
    class _Stall(io.BytesIO):
        def read(self, *a):
            raise TimeoutError("read timed out")

    def test_body_read_timeout_is_a_meridian_timeout(self):
        def t(*a):
            return 200, {}, self._Stall()
        with self.assertRaises(MeridianTimeoutError):
            MeridianClient("https://x.test", KEY, transport=t, retries=0).freshness()

    def test_download_read_timeout_leaves_no_partial_file(self):
        def t(*a):
            return 200, {}, self._Stall()
        with tempfile.TemporaryDirectory() as d:
            dest = str(Path(d) / "a.bin")
            with self.assertRaises(MeridianTimeoutError):
                MeridianClient("https://x.test", KEY, transport=t, retries=0).download_artifact("a", dest)
            self.assertEqual(list(Path(d).iterdir()), [])


class Downloads(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.dest = str(Path(self.t.name) / "p.mrregion")
        self.data = b"PK-fake-package" * 1000
        self.sha = hashlib.sha256(self.data).hexdigest()

    def test_verified_download(self):
        f = Fake((200, {"X-Checksum-Sha256": self.sha}, self.data))
        r = client(f).download_artifact("a1", self.dest)
        self.assertEqual((r["sha256"], r["size_bytes"], r["verified"]), (self.sha, len(self.data), True))
        self.assertEqual(Path(self.dest).read_bytes(), self.data)
        self.assertFalse(Path(self.dest + ".part").exists())

    def test_corrupted_download_is_rejected_and_leaves_nothing(self):
        f = Fake((200, {"X-Checksum-Sha256": self.sha}, self.data[:-1] + b"X"))
        with self.assertRaises(MeridianChecksumError):
            client(f).download_artifact("a1", self.dest)
        self.assertFalse(Path(self.dest).exists())
        self.assertFalse(Path(self.dest + ".part").exists())

    def test_expected_hash_must_agree_with_header(self):
        f = Fake((200, {"X-Checksum-Sha256": self.sha}, self.data))
        with self.assertRaises(MeridianChecksumError):
            client(f).download_artifact("a1", self.dest, expected_sha256="0" * 64)
        self.assertFalse(Path(self.dest).exists())

    def test_unverifiable_download_is_flagged_not_claimed(self):
        r = client(Fake((200, {}, self.data))).download_artifact("a1", self.dest)
        self.assertFalse(r["verified"])

    def test_http_error_downloads_nothing(self):
        f = Fake((404, {}, {"error": {"code": "not_found", "message": "gone"}}))
        with self.assertRaises(MeridianError):
            client(f).download_artifact("a1", self.dest)
        self.assertFalse(Path(self.dest).exists())


class RealHttp(unittest.TestCase):
    """The default urllib transport against real local servers."""

    @staticmethod
    def serve(handler_cls):
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        return srv

    def test_redirect_is_refused_and_key_not_forwarded(self):
        seen = []

        class Target(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                seen.append(self.headers.get("Authorization"))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"{}")

            def log_message(self, *a): pass
        tgt = self.serve(Target)
        self.addCleanup(tgt.shutdown)

        class Redir(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(302)
                self.send_header("Location", f"http://127.0.0.1:{tgt.server_port}/leak")
                self.end_headers()

            def log_message(self, *a): pass
        red = self.serve(Redir)
        self.addCleanup(red.shutdown)
        c = MeridianClient(f"http://127.0.0.1:{red.server_port}", KEY, retries=0)
        with self.assertRaises(MeridianError) as cm:
            c.freshness()
        self.assertEqual(cm.exception.code, "redirect_refused")
        self.assertEqual(seen, [], "the API key must not reach the redirect target")

    def test_json_roundtrip_and_auth_header_over_http(self):
        got = {}

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                got["auth"], got["path"] = self.headers.get("Authorization"), self.path
                body = json.dumps({"ok": True, "version": "t"}).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a): pass
        srv = self.serve(H)
        self.addCleanup(srv.shutdown)
        r = MeridianClient(f"http://127.0.0.1:{srv.server_port}", KEY).system_health()
        self.assertEqual(r["ok"], True)
        self.assertEqual((got["auth"], got["path"]), (f"Bearer {KEY}", "/health"))

    def test_timeout_maps_to_timeout_error(self):
        class Slow(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                import time
                time.sleep(1.5)

            def log_message(self, *a): pass
        srv = self.serve(Slow)
        self.addCleanup(srv.shutdown)
        with self.assertRaises(MeridianTimeoutError):
            MeridianClient(f"http://127.0.0.1:{srv.server_port}", KEY, timeout=0.2, retries=0).freshness()


class DatasetCatalogueContract(unittest.TestCase):
    def test_datasets_method_preserves_transparency_fields(self):
        from meridian_client import DatasetInfo, transparency_view

        payload = {
            "datasets": [{
                "dataset_id": "example-boundaries",
                "licence": {
                    "name": "Example Attribution Licence",
                    "spdx_id": "CC-BY-4.0",
                    "attribution": "Example Publisher",
                    "verification": {
                        "status": "verified",
                        "evaluated_at": "2026-12-21",
                        "observed_at": None,
                    },
                },
                "independently_verified": True,
                "known_limitations": ["European coverage only."],
                "dates": {
                    "published": "2026-01-28",
                    "last_updated": "2026-01-28",
                    "licence_evaluated": "2026-12-22",
                },
                "staleness": {
                    "status": "unknown",
                    "probe": "not_performed",
                },
            }],
        }
        f = Fake((200, {}, payload))
        c = client(f)
        self.assertTrue(callable(getattr(c, "datasets", None)))
        out = c.datasets()
        self.assertEqual(f.calls[0]["url"],
                         "https://api.example.test/v1/data/datasets")
        ds = out["datasets"][0]
        self.assertEqual(ds["licence"]["spdx_id"], "CC-BY-4.0")
        self.assertEqual(ds["licence"]["attribution"], "Example Publisher")
        self.assertEqual(ds["licence"]["verification"]["status"], "verified")
        self.assertEqual(ds["known_limitations"], ["European coverage only."])
        self.assertEqual(ds["staleness"]["probe"], "not_performed")
        view = transparency_view(ds)
        self.assertEqual(view["licence"]["spdx_id"], "CC-BY-4.0")
        self.assertEqual(view["known_limitations"], ["European coverage only."])
        # TypedDict is a documentation contract; required key is dataset_id.
        typed: DatasetInfo = ds
        self.assertEqual(typed["dataset_id"], "example-boundaries")

    def test_transparency_view_does_not_invent_missing_fields(self):
        from meridian_client import transparency_view
        self.assertEqual(transparency_view({"dataset_id": "x"}),
                         {"dataset_id": "x"})

    def test_verified_licence_does_not_imply_independent_review(self):
        payload = {
            "datasets": [{
                "dataset_id": "pdok-bestuurlijke-gebieden",
                "licence": {
                    "verification": {"status": "verified"},
                },
                "independently_verified": False,
                "known_limitations": [
                    "NOT independently reviewed — rule admitted.",
                ],
            }],
        }
        ds = client(Fake((200, {}, payload))).datasets()["datasets"][0]
        self.assertEqual(ds["licence"]["verification"]["status"], "verified")
        self.assertIs(ds["independently_verified"], False)
        from meridian_client import transparency_view
        self.assertIs(transparency_view(ds)["independently_verified"], False)


class SearchAndCoverageContract(unittest.TestCase):
    def test_geocode_hits_preserve_entity_class_and_admin_names(self):
        from meridian_client import GeocodeHit

        hit = {
            "entity_id": "e1",
            "public_id": "mer:entity/e1",
            "name": "Utrecht",
            "feature_type": "region",
            "entity_class": "boundary",
            "admin1": "Utrecht",
            "admin2": "Utrecht",
            "country_code": "NL",
        }
        payload = {"generation_id": "g1", "query": "Utrecht", "results": [hit]}
        f = Fake((200, {}, payload))
        out = client(f).geocode_forward("Utrecht", country="NL")
        self.assertTrue(f.calls[0]["url"].startswith(
            "https://api.example.test/v1/geocode/forward?"))
        got = out["results"][0]
        self.assertEqual(got["entity_class"], "boundary")
        self.assertEqual(got["admin1"], "Utrecht")
        self.assertEqual(got["admin2"], "Utrecht")
        typed: GeocodeHit = got
        self.assertEqual(typed["name"], "Utrecht")

    def test_geocode_hits_preserve_matched_name_object(self):
        from meridian_client import GeocodeHit
        from meridian_client.types import MatchedName

        matched: MatchedName = {
            "name": "Αθήνα", "kind": "alt", "lang": "und", "script": "grek",
        }
        hit = {
            "entity_id": "e-athens",
            "public_id": "mer:entity/e-athens",
            "name": "Athens",
            "matched_name": matched,
            "country_code": "GR",
        }
        payload = {"generation_id": "g1", "query": "Αθήνα", "results": [hit]}
        f = Fake((200, {}, payload))
        out = client(f).geocode_forward("Αθήνα", country="GR")
        got = out["results"][0]
        self.assertEqual(got["name"], "Athens")
        self.assertEqual(got["matched_name"]["name"], "Αθήνα")
        typed: GeocodeHit = got
        self.assertEqual(typed["matched_name"]["name"], "Αθήνα")

    def test_autocomplete_preserves_entity_class_and_admin1(self):
        from meridian_client import AutocompleteSuggestion

        payload = {
            "generation_id": "g1",
            "query": "Utr",
            "suggestions": [{
                "entity_id": "e1",
                "public_id": "mer:entity/e1",
                "name": "Utrecht",
                "display_name": "Utrecht",
                "feature_type": "region",
                "entity_class": "first_order_admin",
                "admin1": "Utrecht",
                "country_code": "NL",
            }],
        }
        f = Fake((200, {}, payload))
        out = client(f).autocomplete("Utr", country="NL")
        self.assertIn("/v1/autocomplete?", f.calls[0]["url"])
        sugg = out["suggestions"][0]
        self.assertEqual(sugg["entity_class"], "first_order_admin")
        self.assertEqual(sugg["admin1"], "Utrecht")
        self.assertNotIn("admin2", sugg)
        typed: AutocompleteSuggestion = sugg
        self.assertEqual(typed["name"], "Utrecht")

    def test_coverage_preserves_scope_and_dimension_states(self):
        from meridian_client import CoverageReport

        payload = {
            "search": {
                "status": "active",
                "documents": 20,
                "scope": "nl",
                "scopes": ["nl"],
            },
            "dimensions": {
                "administrative": {
                    "state": "api_available",
                    "entity_count": 342,
                    "search_doc_count": 342,
                    "staged_count": 0,
                },
                "streets_and_addresses": {
                    "state": "unavailable",
                    "address_count": 0,
                    "search_doc_count": 0,
                },
                "provenance": {
                    "state": "incomplete",
                    "published_datasets": 1,
                    "independently_verified_datasets": 0,
                },
            },
            "known_gaps": ["No street-address points published in this stack."],
            "freshness": {
                "cadence": {
                    "status": "aging",
                    "summary": {"fresh": 0, "aging": 1, "stale": 0, "unknown": 1},
                    "datasets": [{
                        "dataset_id": "pdok-bestuurlijke-gebieden",
                        "status": "aging",
                        "probe": "not_performed",
                    }],
                    "note": "Cadence staleness from registered dataset dates; probe was not performed.",
                },
                "snapshots": {
                    "status": "unknown",
                    "datasets": [],
                    "summary": {},
                    "note": "No snapshot checks recorded; missing probes are unknown, not current.",
                },
            },
        }
        f = Fake((200, {}, payload))
        out = client(f).coverage()
        self.assertEqual(f.calls[0]["url"],
                         "https://api.example.test/v1/data/coverage")
        self.assertEqual(out["search"]["scope"], "nl")
        self.assertEqual(out["dimensions"]["administrative"]["state"],
                         "api_available")
        self.assertEqual(
            out["dimensions"]["streets_and_addresses"]["state"], "unavailable")
        self.assertEqual(out["dimensions"]["provenance"]["state"], "incomplete")
        self.assertEqual(
            out["dimensions"]["provenance"]["independently_verified_datasets"], 0)
        self.assertEqual(out["freshness"]["cadence"]["status"], "aging")
        self.assertEqual(out["freshness"]["cadence"]["datasets"][0]["probe"],
                         "not_performed")
        self.assertEqual(out["freshness"]["snapshots"]["status"], "unknown")
        typed: CoverageReport = out
        self.assertEqual(typed["search"]["scopes"], ["nl"])
        self.assertEqual(typed["freshness"]["snapshots"]["status"], "unknown")

    def test_coverage_types_declare_freshness_and_independent_counts(self):
        from meridian_client.types import (
            CoverageDimensionCounts, CoverageFreshness, CoverageReport,
        )
        self.assertIn("independently_verified_datasets",
                      CoverageDimensionCounts.__annotations__)
        self.assertIn("published_datasets",
                      CoverageDimensionCounts.__annotations__)
        self.assertIn("cadence", CoverageFreshness.__annotations__)
        self.assertIn("snapshots", CoverageFreshness.__annotations__)
        self.assertIn("freshness", CoverageReport.__annotations__)
        from meridian_client.types import CoverageDimensions
        self.assertIn("buildings", CoverageDimensions.__annotations__)
        catalogue_src = (ROOT / "meridian/gateway/catalogue.py").read_text(
            encoding="utf-8")
        self.assertIn('"freshness"', catalogue_src)
        self.assertIn("snapshot_freshness_summary", catalogue_src)
        self.assertIn("independently_verified_datasets", catalogue_src)

    def test_sdk_types_cover_live_geocode_and_autocomplete_keys(self):
        from meridian_client.types import (
            AUTOCOMPLETE_SUGGESTION_FIELDS, GEOCODE_HIT_FIELDS,
            AutocompleteSuggestion, GeocodeHit,
        )
        geocode_src = (ROOT / "meridian/search/geocode.py").read_text(
            encoding="utf-8")
        shape = geocode_src.split("def _shape_result", 1)[1].split(
            "\ndef ", 1)[0]
        for key in GEOCODE_HIT_FIELDS:
            self.assertIn(f'"{key}"', shape, key)
            self.assertIn(key, GeocodeHit.__annotations__, key)
        auto = geocode_src.split("def autocomplete", 1)[1]
        for key in AUTOCOMPLETE_SUGGESTION_FIELDS:
            self.assertIn(f'"{key}"', auto, key)
            self.assertIn(key, AutocompleteSuggestion.__annotations__, key)
        self.assertIn("entity_class", GeocodeHit.__annotations__)
        self.assertIn("admin1", GeocodeHit.__annotations__)
        self.assertIn("admin2", GeocodeHit.__annotations__)
        self.assertIn("admin2", AutocompleteSuggestion.__annotations__)
        rank_src = (ROOT / "meridian/search/rank.py").read_text(encoding="utf-8")
        self.assertIn('"matched_name": ({"name": best_name["name"]', rank_src)
        self.assertIn("MatchedName", (ROOT / "sdks/python/meridian_client/types.py")
                      .read_text(encoding="utf-8"))


class Parity(unittest.TestCase):
    PY = (ROOT / "sdks/python/meridian_client/client.py").read_text()

    def test_every_endpoint_in_the_typescript_sdk_is_in_the_python_sdk(self):
        ts = (ROOT / "sdks/typescript/src/index.ts").read_text()
        paths = set(re.findall(r'["`](/(?:v1/[a-z0-9/_-]+|health))', ts))
        paths = {re.sub(r"/$", "", p) for p in paths}
        missing = sorted(p for p in paths if p not in self.PY)
        self.assertEqual(missing, [], f"TS endpoints absent from the Python SDK: {missing}")

    def test_openapi_paths_are_covered_or_explicitly_excluded(self):
        spec = json.loads((ROOT / "docs/api/openapi.json").read_text())
        excluded = {  # not client API: operator endpoints and wildcard proxies
            "/v1/admin/keys", "/v1/admin/keys/{key_id}/revoke",
            "/v1/admin/native",
            "/v1/geocode/{rest}", "/v1/raster/{rest}", "/v1/routing/{rest}",
            "/v1/search/{rest}", "/v1/tiles/{rest}", "/v1/system/health",
            "/v1/system/version", "/v1/data/artifacts/{artifact_id}",  # via download_artifact
            "/v1/data/regions/{region_id}/package",                    # via download_region_package
        }
        uncovered = []
        for p in spec["paths"]:
            if p in excluded:
                continue
            literal = re.sub(r"\{[^}]+\}", "", p).rstrip("/")
            if literal not in self.PY:
                uncovered.append(p)
        self.assertEqual(uncovered, [], f"gateway endpoints with no Python SDK method: {uncovered}")


from db_util import requires_pg  # noqa: E402
from test_region_registry import RegionRegistryTest  # noqa: E402


@requires_pg
class GatewayContract(RegionRegistryTest):
    """The SDK against the REAL gateway application (auth, scopes, JSON shapes,
    checksum header) — not a mock of it."""

    def _sdk(self, scopes=None):
        import os
        os.environ["MERIDIAN_ADMIN_TOKEN"] = "test-admin"
        from fastapi.testclient import TestClient
        from meridian.gateway import auth, server
        key = auth.create_key(self.conn, actor="t", scopes=scopes or list(auth.SCOPES),
                              environment="dev", rate_limit_rpm=100000)["api_key"]
        tc = TestClient(server.app)

        def transport(method, url, headers, body, timeout):
            from urllib.parse import urlsplit
            s = urlsplit(url)
            r = tc.request(method, s.path + (f"?{s.query}" if s.query else ""),
                           headers=headers, content=body)
            return r.status_code, {k.lower(): v for k, v in r.headers.items()}, io.BytesIO(r.content)
        return MeridianClient("http://testserver", key, transport=transport, retries=0)

    def test_catalogue_download_and_errors_against_the_real_gateway(self):
        sdk = self._sdk()
        reg = self._reg()
        self.assertEqual({r["region_id"] for r in sdk.region_packages()["regions"]}, {"ch", "jp"})
        with self.assertRaises(MeridianError) as cm:
            sdk.region_package("nope")
        self.assertEqual(cm.exception.status, 404)
        r = reg.build_release(self.conn, "ch", store=self.store)
        reg.activate_release(self.conn, r["release_id"])
        info = sdk.region_package("ch")
        self.assertEqual(info["state"], "current")
        out = Path(self.tmp.name) / "ch.mrregion"
        res = sdk.download_region_package("ch", str(out))
        self.assertTrue(res["verified"])
        self.assertEqual(res["sha256"], r["package_sha256"])
        self.assertEqual(hashlib.sha256(out.read_bytes()).hexdigest(), r["package_sha256"])
        # the survey endpoints return JSON dicts the SDK passes through
        for call in (sdk.freshness, sdk.datasets, sdk.coverage, sdk.system_capabilities):
            self.assertIsInstance(call(), dict)

    def test_scope_is_enforced_through_the_sdk(self):
        sdk = self._sdk(scopes=["search:read"])
        with self.assertRaises(MeridianError) as cm:
            sdk.region_packages()
        self.assertEqual(cm.exception.status, 403)

    def test_bad_key_is_401(self):
        sdk = self._sdk()
        bad = MeridianClient("http://testserver", "mrk_d_" + "z" * 40, transport=sdk._transport, retries=0)
        with self.assertRaises(MeridianError) as cm:
            bad.region_packages()
        self.assertIn(cm.exception.status, (401, 403))


class HealthAndQcHelpers(unittest.TestCase):
    def test_health_hits_unauthenticated_path(self):
        f = Fake((200, {}, {"ok": True, "service": "meridian-gateway"}))
        c = client(f)
        self.assertTrue(c.health().get("ok"))
        self.assertEqual(f.calls[0]["url"], "https://api.example.test/health")
        self.assertEqual(f.calls[0]["method"], "GET")

    def test_is_gateway_draining(self):
        self.assertTrue(MeridianClient.is_gateway_draining(
            MeridianError(503, "gateway_draining", "draining")))
        self.assertFalse(MeridianClient.is_gateway_draining(
            MeridianError(500, "boom", "nope")))

    def test_map_match_qc_extract(self):
        self.assertEqual(
            MeridianClient.map_match_qc({"qc": {"match_fraction": 1.0}})[
                "match_fraction"],
            1.0)
        self.assertIsNone(MeridianClient.map_match_qc({"matched": 2}))

    def test_map_match_summary_computes_breaks(self):
        s = MeridianClient.map_match_summary({
            "matches": [
                {"edge_id": 1, "from_node": 0, "to_node": 1, "distance_m": 1},
                {"edge_id": 9, "from_node": 8, "to_node": 9, "distance_m": 1},
            ],
        })
        self.assertIsNotNone(s)
        self.assertEqual(s["edge_transition_break_count"], 1)
        self.assertEqual(
            MeridianClient.map_match_summary({
                "qc": {"match_fraction": 1.0, "edge_transition_break_count": 0},
            })["edge_transition_break_count"],
            0)

    def test_route_alternatives_summary(self):
        s = MeridianClient.route_alternatives_summary({
            "best_cost": 100.0,
            "alternatives": [
                {"stretch": 1.1, "shared_fraction": 0.4},
            ],
        })
        self.assertIsNotNone(s)
        self.assertEqual(s["alternative_count"], 1)
        self.assertIsNone(MeridianClient.route_alternatives_summary({}))


class LegacyGatewayClientShim(unittest.TestCase):
    """``meridian.gateway.client`` must not ship the unencoded M8 client (#36)."""

    def test_import_emits_deprecation_and_reexports_sdk(self):
        sys.modules.pop("meridian.gateway.client", None)
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always", DeprecationWarning)
            mod = importlib.import_module("meridian.gateway.client")
        self.assertTrue(
            any(issubclass(w.category, DeprecationWarning)
                and "meridian_client" in str(w.message)
                for w in caught),
            msg=f"expected DeprecationWarning pointing at meridian_client; got {caught!r}",
        )
        self.assertIs(mod.MeridianClient, MeridianClient)
        f = Fake((200, {}, {}))
        c = mod.MeridianClient("https://api.example.test/", KEY, transport=f, retries=0)
        c.release("../admin/keys")
        self.assertIn(
            "/v1/data/releases/" + urllib.parse.quote("../admin/keys", safe=""),
            f.calls[-1]["url"],
        )


if __name__ == "__main__":
    unittest.main()
