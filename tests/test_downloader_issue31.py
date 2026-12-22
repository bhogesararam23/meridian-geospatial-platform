#!/usr/bin/env python3
"""Issue #31 — download deadline, throughput floor, multi-IP pinned fallback."""
from __future__ import annotations

import io
import json
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from meridian.acquire import downloader  # noqa: E402
from meridian.acquire.urlsafety import order_host_ips  # noqa: E402
from meridian.archive.store import ArchiveStore  # noqa: E402


class OrderHostIpsTest(unittest.TestCase):
    def test_ipv4_before_ipv6_not_string_sort(self):
        ips = order_host_ips(["2600:1f18::1", "52.1.1.1", "93.184.216.34"])
        self.assertEqual(ips[0], "52.1.1.1")
        self.assertEqual(ips[1], "93.184.216.34")
        self.assertEqual(ips[2], "2600:1f18::1")


class SlowStream:
    def __init__(self, nbytes: int, *, delay_s: float):
        self._left = nbytes
        self._delay = delay_s
        self._lock = threading.Lock()

    def read(self, n=-1):
        with self._lock:
            if self._left <= 0:
                return b""
            time.sleep(self._delay)
            want = self._left if n < 0 else min(n, self._left)
            chunk = min(64, want)
            self._left -= chunk
            return b"x" * chunk

    def close(self):
        pass


class DownloaderDeadlineTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = ArchiveStore(Path(self.tmp.name) / "arc")

    def tearDown(self):
        self.tmp.cleanup()

    def test_deadline_aborts_slow_drip(self):
        def opener(url, timeout):
            return SlowStream(500_000, delay_s=0.05), {"Content-Type": "application/octet-stream"}

        with self.assertRaises(downloader.DownloadError) as ctx:
            downloader.download(
                "https://example.com/slow", self.store,
                opener=opener, resolver=lambda h, p: ["93.184.216.34"],
                deadline=0.35, min_throughput_bps=0,
            )
        self.assertIn("deadline", str(ctx.exception).lower())

    def test_throughput_floor_aborts_crawl(self):
        def opener(url, timeout):
            # one tiny chunk per read; overall rate stays tiny
            return SlowStream(4096, delay_s=0.08), {"Content-Type": "application/octet-stream"}

        with self.assertRaises(downloader.DownloadError) as ctx:
            downloader.download(
                "https://example.com/crawl", self.store,
                opener=opener, resolver=lambda h, p: ["93.184.216.34"],
                deadline=30.0, min_throughput_bps=20_000,
                throughput_window_s=0.25,
            )
        self.assertIn("throughput", str(ctx.exception).lower())

    def test_pinned_ip_recorded_in_ledger(self):
        data = b"pinned ledger bytes"
        def opener(url, timeout):
            return (io.BytesIO(data), {"Content-Type": "application/octet-stream"})
        meta = {"dataset_id": "ds-ledger"}
        downloader.download(
            "https://example.com/f.bin", self.store,
            opener=opener, resolver=lambda h, p: ["93.184.216.34"],
            meta=meta, min_throughput_bps=0,
        )
        ledger_path = self.store.root / "ledger.jsonl"
        last = json.loads(ledger_path.read_text(encoding="utf-8").strip().splitlines()[-1])
        self.assertEqual(last["meta"].get("dataset_id"), "ds-ledger")


class PinnedIpFallbackTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = ArchiveStore(Path(self.tmp.name) / "arc")

    def tearDown(self):
        self.tmp.cleanup()

    def test_download_pinned_records_used_ip(self):
        data = b"from pinned transport"

        class Resp:
            status = 200
            _buf = io.BytesIO(data)

            def getheader(self, name):
                return None

            def getheaders(self):
                return [("Content-Type", "application/octet-stream")]

            def read(self, n=-1):
                return Resp._buf.read(n)

        class Conn:
            def close(self):
                pass

        def fake_open(info, timeout):
            Resp._buf = io.BytesIO(data)
            return Conn(), Resp(), info["ips"][0]

        def resolver(h, p):
            return order_host_ips(["2600:dead::1", "93.184.216.34"])
        with mock.patch.object(downloader, "_open_pinned", side_effect=fake_open):
            downloader.download(
                "https://example.com/f.bin", self.store,
                resolver=resolver, min_throughput_bps=0,
            )
        ledger_path = self.store.root / "ledger.jsonl"
        last = json.loads(ledger_path.read_text(encoding="utf-8").strip().splitlines()[-1])
        self.assertEqual(last["meta"].get("pinned_ip"), "93.184.216.34")

    def test_tries_each_address_until_one_connects(self):
        info = {
            "scheme": "https", "host": "example.com", "port": 443,
            "path": "/f.bin",
            "ips": ["2600:dead::1", "93.184.216.34"],
        }
        attempts: list[str] = []

        class FakeResp:
            status = 200

            def getheader(self, name):
                return None

            def getheaders(self):
                return [("Content-Type", "application/octet-stream")]

            def read(self, n=-1):
                return b""

        class FakeConn:
            def close(self):
                pass

        def fake_connect(ip, conn_info, timeout):
            attempts.append(ip)
            if ip.startswith("2600:"):
                raise OSError("network unreachable")
            return FakeConn(), FakeResp()

        with mock.patch.object(downloader, "_connect_pinned", side_effect=fake_connect):
            conn, resp, pinned = downloader._open_pinned(info, timeout=5.0)
        self.assertEqual(attempts, ["2600:dead::1", "93.184.216.34"])
        self.assertEqual(pinned, "93.184.216.34")
        conn.close()


if __name__ == "__main__":
    unittest.main()