"""Review G2 finding: the freshness probe had none of the SSRF controls
acquisition has (private addresses, scheme, credentials, redirect hops)."""
import unittest
from unittest import mock

from meridian import freshness


PUBLIC = lambda host, port: ["93.184.216.34"]  # noqa: E731


class _Resp:
    def __init__(self, status, headers=None, url="https://pub.example/x"):
        self.status_code = status
        self.headers = headers or {}
        self.url = url


class ProbeSafetyTest(unittest.TestCase):
    def test_literal_private_and_loopback_addresses_are_refused(self):
        for url in ("https://127.0.0.1/data.zip",
                    "https://169.254.169.254/latest/meta-data",
                    "https://10.0.0.5/x", "https://[::1]/x"):
            r = freshness._probe(url)
            self.assertIn("error", r, url)
            self.assertIn("UrlSafetyError", r["error"], url)

    def test_non_https_and_credentials_are_refused(self):
        for url in ("http://example.org/x", "file:///etc/passwd",
                    "https://user:pw@example.org/x"):
            self.assertIn("UrlSafetyError",
                          freshness._probe(url).get("error", ""), url)

    def test_redirect_to_private_address_is_refused(self):
        calls = []

        class FakeClient:
            def __init__(self, *a, **kw):
                assert kw.get("follow_redirects") is False, \
                    "redirects must be validated hop by hop"

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def head(self, url):
                calls.append(url)
                return _Resp(302, {"location": "https://127.0.0.1/secret"},
                             url)
        with mock.patch.object(freshness.httpx, "Client", FakeClient):
            r = freshness._probe("https://pub.example/x",
                                 resolver=PUBLIC)
        self.assertIn("UrlSafetyError", r.get("error", ""))
        self.assertEqual(calls, ["https://pub.example/x"])   # no 2nd hop

    def test_public_redirect_chain_is_followed_and_capped(self):
        class FakeClient:
            n = 0

            def __init__(self, *a, **kw):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def head(self, url):
                FakeClient.n += 1
                return _Resp(302, {"location": "https://pub.example/loop"},
                             url)
        with mock.patch.object(freshness.httpx, "Client", FakeClient):
            r = freshness._probe("https://pub.example/x",
                                 resolver=PUBLIC)
        self.assertIn("too many redirects", r.get("error", ""))
        self.assertLessEqual(FakeClient.n, 6)

    def test_public_ok_probe_returns_header_facts(self):
        class FakeClient:
            def __init__(self, *a, **kw):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def head(self, url):
                return _Resp(200, {"content-length": "42",
                                   "last-modified": "Fri, 04 Dec 2026"}, url)
        with mock.patch.object(freshness.httpx, "Client", FakeClient):
            r = freshness._probe("https://pub.example/x",
                                 resolver=PUBLIC)
        self.assertEqual(r["http_status"], 200)
        self.assertEqual(r["content_length"], 42)


class RangeFallbackStreamsTest(unittest.TestCase):
    """Code review finding: the GET fallback must not read a body."""

    def test_fallback_does_not_download_the_body(self):
        state = {"read": False}

        class Body(_Resp):
            @property
            def content(self):               # reading it is the failure
                state["read"] = True
                return b"x" * 10

        class FakeClient:
            def __init__(self, *a, **kw):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def head(self, url):
                return _Resp(405, {}, url)

            def get(self, *a, **kw):
                raise AssertionError("non-streaming GET would read the body")

            def stream(self, method, url, headers=None):
                from contextlib import contextmanager

                @contextmanager
                def cm():
                    yield Body(200, {"content-length": "422584291"}, url)
                return cm()
        with mock.patch.object(freshness.httpx, "Client", FakeClient):
            r = freshness._probe("https://pub.example/x", resolver=PUBLIC)
        self.assertEqual(r["http_status"], 200)
        self.assertEqual(r["content_length"], 422584291)
        self.assertFalse(state["read"])

    def test_head_404_falls_back_to_streamed_get_range(self):
        # Measured: PDOK BGT items URL answered HEAD 404 and GET 200.
        state = {"read": False, "get_calls": 0}

        class Body(_Resp):
            @property
            def content(self):
                state["read"] = True
                return b"x" * 10

        class FakeClient:
            def __init__(self, *a, **kw):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def head(self, url):
                return _Resp(404, {"content-length": "43"}, url)

            def get(self, *a, **kw):
                raise AssertionError("non-streaming GET would read the body")

            def stream(self, method, url, headers=None):
                from contextlib import contextmanager
                state["get_calls"] += 1
                self.assert_range = headers

                @contextmanager
                def cm():
                    yield Body(200, {"content-length": "118870",
                                     "etag": '"ogc"'}, url)
                return cm()

        with mock.patch.object(freshness.httpx, "Client", FakeClient):
            r = freshness._probe("https://pub.example/x", resolver=PUBLIC)
        self.assertEqual(r["http_status"], 200)
        self.assertEqual(r["content_length"], 118870)
        self.assertEqual(state["get_calls"], 1)
        self.assertFalse(state["read"])

    def test_head_and_get_404_stay_unavailable(self):
        class FakeClient:
            def __init__(self, *a, **kw):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def head(self, url):
                return _Resp(404, {"content-length": "9"}, url)

            def get(self, *a, **kw):
                raise AssertionError("non-streaming GET would read the body")

            def stream(self, method, url, headers=None):
                from contextlib import contextmanager

                @contextmanager
                def cm():
                    yield _Resp(404, {"content-length": "9"}, url)
                return cm()

        with mock.patch.object(freshness.httpx, "Client", FakeClient):
            r = freshness._probe("https://pub.example/missing",
                                 resolver=PUBLIC)
        self.assertEqual(r["http_status"], 404)


if __name__ == "__main__":
    unittest.main()
