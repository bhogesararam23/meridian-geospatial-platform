#!/usr/bin/env python3
"""e2e/run.mjs screenshot paths must join into e2e/artifacts/ (#27)."""
from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "e2e" / "run.mjs"


class E2EScreenshotPathTest(unittest.TestCase):
    def test_join_out_filenames(self):
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertIn('join(OUT, "desktop.png")', text)
        self.assertIn('join(OUT, "raster-down.png")', text)
        self.assertIn('join(OUT, "mobile.png")', text)
        self.assertNotIn("${OUT}desktop.png", text)
        self.assertNotIn("${OUT}mobile.png", text)
        self.assertNotIn("${OUT}raster-down.png", text)

    def test_stray_pngs_not_tracked_next_to_script(self):
        for name in (
            "artifactsdesktop.png",
            "artifactsmobile.png",
            "artifactsraster-down.png",
        ):
            self.assertFalse(
                (ROOT / "e2e" / name).exists(),
                f"stray screenshot {name} must not remain in e2e/",
            )


if __name__ == "__main__":
    unittest.main()
