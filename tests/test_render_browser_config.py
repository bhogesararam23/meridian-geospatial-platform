"""Runtime config.js generation (#20)."""
from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_SCRIPT = ROOT / "scripts" / "render_browser_config.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("render_browser_config", _SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


_rbc = _load_module()


class RenderBrowserConfigTest(unittest.TestCase):
    def test_json_escapes_metacharacters(self):
        body = _rbc.render_config_js(
            api_url='https://x/"\\',
            api_key='mrk_d_%s";alert(1);//',
        )
        self.assertTrue(body.startswith("window.MERIDIAN_CONFIG="))
        payload = body[len("window.MERIDIAN_CONFIG=") :].rstrip(";\n")
        parsed = json.loads(payload)
        self.assertEqual(parsed["apiUrl"], 'https://x/"\\')
        self.assertEqual(parsed["apiKey"], 'mrk_d_%s";alert(1);//')

    def test_writes_output_path(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "nested" / "config.js"
            import os

            os.environ["MERIDIAN_CONFIG_OUT"] = str(out)
            try:
                self.assertEqual(_rbc.main(), 0)
            finally:
                os.environ.pop("MERIDIAN_CONFIG_OUT", None)
            text = out.read_text(encoding="utf-8")
            self.assertIn("window.MERIDIAN_CONFIG=", text)
            json.loads(text.split("=", 1)[1].rstrip(";\n"))


if __name__ == "__main__":
    unittest.main()