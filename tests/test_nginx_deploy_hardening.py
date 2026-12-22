"""nginx deploy front-door checks (#20)."""
from __future__ import annotations

import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NGINX_CONF = ROOT / "deploy" / "nginx.conf"
INDEX = ROOT / "renderer" / "public" / "index.html"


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


if __name__ == "__main__":
    unittest.main()