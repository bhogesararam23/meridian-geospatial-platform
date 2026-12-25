"""nginx deploy front-door checks (#20, #145)."""
from __future__ import annotations

import re
import shutil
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
        # No import map at all: browsers only implement INLINE import
        # maps, which script-src 'self' forbids, and external
        # <script type="importmap" src=...> is not fetched by any
        # shipping browser — src/geometry.js imports ../vendor/earcut.js
        # directly instead (#131).
        self.assertNotIn("importmap", html)
        self.assertIn('href="/app.css"', html)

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

    def test_dockerignore_excludes_local_browser_config_and_dist(self):
        """Local config.js / dist must stay out of the image build context (#186)."""
        dockerignore = (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()
        lines = [ln.strip() for ln in dockerignore if ln.strip() and not ln.strip().startswith("#")]
        self.assertIn("renderer/public/config.js", lines)
        self.assertTrue(
            "renderer/dist" in lines or "renderer/dist/" in lines,
            "renderer/dist must be excluded from the Docker build context",
        )

    def test_webdist_copies_web_assets_before_rendering_config(self):
        """Runtime config.js must overwrite any baked copy (#186)."""
        text = (ROOT / "docker-compose.deploy.yml").read_text(encoding="utf-8")
        start = text.index("\n  webdist:")
        end = text.index("\n  web:", start)
        block = text[start:end]
        copy_at = block.find("cp -r /app/web/. /out/")
        render_at = block.find("python /app/scripts/render_browser_config.py")
        self.assertNotEqual(copy_at, -1, "webdist must copy built web assets into /out")
        self.assertNotEqual(render_at, -1, "webdist must render config.js")
        self.assertLess(
            copy_at,
            render_at,
            "webdist must copy built web assets before rendering config.js",
        )

    def test_self_hosted_docs_match_webdist_copy_then_render(self):
        """SELF_HOSTED.md must describe the runtime copy-then-render order (#186)."""
        text = (ROOT / "docs" / "deployment" / "SELF_HOSTED.md").read_text(encoding="utf-8")
        copy_phrase = "copies the image's built web assets"
        render_phrase = "then generates `config.js`"
        self.assertIn(copy_phrase, text)
        self.assertIn(render_phrase, text)
        self.assertLess(text.index(copy_phrase), text.index(render_phrase))
        self.assertIn("renderer/public/config.js", text)
        self.assertIn("renderer/dist", text)

    def test_nginx_syntax(self):
        """nginx -t with our conf.d snippet (matches deployment-config CI)."""
        docker = shutil.which("docker")
        if docker is None or subprocess.run(
                [docker, "version"], capture_output=True).returncode != 0:
            self.skipTest("docker not available")
        # Compose resolves `gateway` on the meridian network; offline `nginx -t`
        # needs a stub host so upstream names resolve at config-check time.
        r = subprocess.run(
            [
                docker,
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

    def test_live_stack_ci_runs_tile_burst_through_nginx(self):
        """#145: the live-stack job must start nginx and run the burst
        script through it, not only the direct gateway journey."""
        workflow = (
            ROOT / ".github" / "workflows" / "integration-stack.yml"
        ).read_text(encoding="utf-8")
        self.assertIn("webdist web", workflow)
        self.assertIn("http://127.0.0.1:18080/healthz", workflow)
        self.assertIn("node e2e/live_burst.mjs", workflow)
        self.assertIn("E2E_WEB=http://127.0.0.1:18080", workflow)
        self.assertIn("/tmp/live-burst.txt", workflow)

        script = (ROOT / "e2e" / "live_burst.mjs").read_text(encoding="utf-8")
        self.assertIn("const TILE_PATH = \"/v1/tiles/", script)
        self.assertIn('const RANGE = "bytes=', script)
        self.assertIn("Range: RANGE", script)
        valid = re.search(r"const VALID_REQUESTS = (\d+);", script)
        budget = re.search(r"const VALID_BUDGET_MS = (\d+);", script)
        self.assertIsNotNone(valid)
        self.assertGreaterEqual(int(valid.group(1)), 200)
        self.assertIsNotNone(budget)
        self.assertLessEqual(int(budget.group(1)), 2000)
        concurrency = re.search(r"const VALID_CONCURRENCY = (\d+);", script)
        self.assertIsNotNone(concurrency)
        self.assertLess(int(concurrency.group(1)), 64, "must stay under limit_conn 64")
        self.assertIn("issuedAt", script)
        self.assertIn("issueElapsed", script)
        self.assertIn("COMPLETION_BUDGET_MS", script)
        self.assertIn("E2E_WEB", script)
        self.assertIn("/v1/tiles/", script)

    def test_integration_webdist_matches_deploy_root_copy_render(self):
        """#145 live-stack needs a working nginx webroot: webdist runs as
        root, copies built assets before rendering config.js, and web serves
        the volume (no host renderer/dist bind that does not exist in CI)."""
        text = (ROOT / "docker-compose.integration.yml").read_text(encoding="utf-8")
        start = text.index("\n  webdist:")
        end = text.index("\n  web:", start)
        block = text[start:end]
        self.assertIn('user: "0:0"', block)
        self.assertIn("entrypoint: [\"sh\", \"-c\"]", block)
        copy_at = block.find("cp -r /app/web/. /out/")
        render_at = block.find("python /app/scripts/render_browser_config.py")
        self.assertNotEqual(copy_at, -1)
        self.assertNotEqual(render_at, -1)
        self.assertLess(copy_at, render_at)
        web_block = text[end:text.index("\nnetworks:", end)]
        self.assertIn("webroot_integration:/usr/share/nginx/html:ro", web_block)
        self.assertNotIn("renderer/dist", web_block)

    def test_self_hosted_docs_describe_live_burst_evidence(self):
        docs = SELF_HOSTED.read_text(encoding="utf-8")
        self.assertIn("e2e/live_burst.mjs", docs)
        self.assertIn("Range", docs)
        self.assertIn("404", docs)


if __name__ == "__main__":
    unittest.main()