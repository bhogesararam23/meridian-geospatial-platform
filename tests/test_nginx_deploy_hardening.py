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