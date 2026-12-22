"""nginx deploy front-door checks (#20, #145)."""
from __future__ import annotations

import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NGINX_CONF = ROOT / "deploy" / "nginx.conf"
INDEX = ROOT / "renderer" / "public" / "index.html"
SELF_HOSTED = ROOT / "docs" / "deployment" / "SELF_HOSTED.md"


def _zone_rate_rps(text: str, zone: str) -> int:
    match = re.search(
        rf"limit_req_zone\s+\S+\s+zone={re.escape(zone)}:\S+\s+rate=(\d+)r/s;",
        text,
    )
    if match is None:
        raise AssertionError(f"missing limit_req_zone for {zone}")
    return int(match.group(1))


def _location_block(text: str, header: str) -> str:
    start = text.find(header)
    if start < 0:
        raise AssertionError(f"missing location header: {header}")
    brace = text.find("{", start)
    if brace < 0:
        raise AssertionError(f"missing '{{' after {header}")
    depth = 0
    for idx, char in enumerate(text[brace:], start=brace):
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return text[start : idx + 1]
    raise AssertionError(f"unclosed location block: {header}")


class NginxDeployHardeningTest(unittest.TestCase):
    def test_origin_conf_contains_security_and_limits(self):
        text = NGINX_CONF.read_text(encoding="utf-8")
        self.assertIn("server_tokens off", text)
        self.assertIn("X-Content-Type-Options", text)
        self.assertIn("Content-Security-Policy", text)
        self.assertNotIn("unpkg.com", text)
        self.assertNotIn("compare.html", text)
        self.assertIn("script-src 'self'", text)
        self.assertIn("limit_req_zone", text)
        self.assertIn("limit_conn_zone", text)
        self.assertIn("gzip on", text)
        self.assertIn("proxy_set_header X-Forwarded-For $remote_addr", text)
        self.assertIn("proxy_read_timeout 600s", text)
        self.assertIn("proxy_read_timeout 90s", text)

    def test_compare_page_is_not_in_the_production_public_tree(self):
        public = ROOT / "renderer" / "public"
        self.assertFalse((public / "compare.html").exists())
        self.assertTrue((ROOT / "renderer" / "dev" / "compare.html").is_file())

    def test_index_has_no_inline_script_or_style_blocks(self):
        html = INDEX.read_text(encoding="utf-8")
        self.assertNotIn("<style>", html)
        self.assertNotIn('type="importmap">\n{', html)
        self.assertIn('href="/app.css"', html)
        self.assertIn('src="/importmap.json"', html)

    def test_dockerignore_allows_render_browser_config(self):
        """Dockerfile COPY scripts/render_browser_config.py must not be excluded."""
        dockerignore = (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()
        lines = [ln.strip() for ln in dockerignore if ln.strip() and not ln.strip().startswith("#")]
        self.assertIn("!scripts/render_browser_config.py", lines)
        if "scripts/" in lines:
            self.assertGreater(
                lines.index("!scripts/render_browser_config.py"),
                lines.index("scripts/"),
                "negation must come after scripts/ in .dockerignore",
            )

    def test_nginx_syntax(self):
        """nginx -t with our conf.d snippet (matches deployment-config CI)."""
        if subprocess.run(["docker", "version"], capture_output=True).returncode != 0:
            self.skipTest("docker not available")
        # Compose resolves `gateway` on the meridian network; offline `nginx -t`
        # needs a stub host so upstream names resolve at config-check time.
        r = subprocess.run(
            [
                "docker",
                "run",
                "--rm",
                "--add-host=gateway:127.0.0.1",
                "-v",
                f"{NGINX_CONF}:/etc/nginx/conf.d/default.conf:ro",
                "nginx:1.27-alpine",
                "nginx",
                "-t",
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(r.returncode, 0, msg=r.stderr + r.stdout)

    def test_tile_paths_have_map_scale_rate_zone(self):
        text = NGINX_CONF.read_text(encoding="utf-8")
        self.assertGreaterEqual(_zone_rate_rps(text, "meridian_tiles"), 100)
        self.assertEqual(_zone_rate_rps(text, "meridian_v1"), 10)

        tiles = _location_block(text, "location ^~ /v1/tiles/")
        self.assertIn("limit_req zone=meridian_tiles", tiles)
        burst = re.search(r"limit_req zone=meridian_tiles burst=(\d+)", tiles)
        self.assertIsNotNone(burst)
        self.assertGreaterEqual(int(burst.group(1)), 200)
        self.assertNotIn("zone=meridian_v1", tiles)

        raster = _location_block(
            text,
            r"location ~ ^/v1/raster/tilesets/[^/]+/[0-9]+/[0-9]+/[0-9]+\.(png|webp|terrarium)$",
        )
        self.assertIn("limit_req zone=meridian_tiles", raster)
        self.assertNotIn("zone=meridian_v1", raster)

        api = _location_block(text, "location /v1/ {")
        self.assertIn("limit_req zone=meridian_v1 burst=20 nodelay;", api)
        self.assertNotIn("meridian_tiles", api)

        data = _location_block(
            text, r"location ~ ^/v1/data/(artifacts/|regions/[^/]+/package)"
        )
        self.assertIn("limit_req zone=meridian_v1 burst=20 nodelay;", data)

    def test_rate_limit_rejections_are_429_json_envelope(self):
        text = NGINX_CONF.read_text(encoding="utf-8")
        self.assertIn("limit_req_status 429;", text)
        self.assertIn("limit_conn_status 429;", text)
        self.assertIn("error_page 429 = @rate_limited;", text)
        body = _location_block(text, "location @rate_limited")
        self.assertIn("default_type application/json;", body)
        self.assertIn('"code":"rate_limited"', body)
        self.assertIn('"message":', body)
        self.assertIn('"request_id":"$request_id"', body)
        self.assertIn("return 429", body)
        # Default nginx reject status must not remain the effective contract.
        self.assertNotIn("limit_req_status 503", text)
        self.assertNotIn("limit_conn_status 503", text)

    def test_self_hosted_docs_state_effective_nginx_limits(self):
        docs = SELF_HOSTED.read_text(encoding="utf-8")
        self.assertIn("100 req/s", docs)
        self.assertIn("10 req/s", docs)
        self.assertIn("burst 300", docs)
        self.assertIn("429", docs)
        self.assertIn("meridian_tiles", docs)
        self.assertIn("/v1/tiles/", docs)
        self.assertIn("PMTiles", docs)
        self.assertIn("rate_limited", docs)
        self.assertRegex(docs, r"6000")


if __name__ == "__main__":
    unittest.main()