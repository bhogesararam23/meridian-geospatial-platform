#!/usr/bin/env python3
"""Native kernel product-image policy guard (#63 / ADR-0019)."""
from __future__ import annotations

import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import check_native_kernels_image as chk  # noqa: E402


MIN_DOCKERFILE = """# syntax=docker/dockerfile:1
# ADR-0019: native kernels are experimental and excluded from this product image.
# The runtime stage excludes Rust/Go toolchains and native/ binaries unless a
# future promote row adds a MERIDIAN_NATIVE_KERNELS feature-flagged stage.
FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY meridian ./meridian
"""

MIN_DISPOSITION = """# Native kernel disposition

## Machine-readable rows (CI)

```
offline_rust_router	keep-opt-in	2027-03-15	bench
rust_rdp_simplify	sunset	2027-03-15	rdp slower
go_meridian_acquire	keep-opt-in	2027-03-15	parity
```
"""


class NativeKernelImagePolicyTest(unittest.TestCase):
    def _write(self, directory: Path, dockerfile: str, disposition: str, compose: str = "services: {}\n") -> None:
        (directory / "Dockerfile").write_text(dockerfile, encoding="utf-8")
        eng = directory / "docs" / "engineering"
        eng.mkdir(parents=True, exist_ok=True)
        (eng / "NATIVE_KERNEL_DISPOSITION.md").write_text(disposition, encoding="utf-8")
        (directory / "docker-compose.deploy.yml").write_text(compose, encoding="utf-8")

    def test_repo_dockerfile_passes(self):
        errors = chk.check()
        self.assertEqual(errors, [], errors)

    def test_flags_rust_toolchain_without_promote(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            bad_df = MIN_DOCKERFILE + "\nRUN curl https://sh.rustup.rs | sh && cargo build\n"
            self._write(d, bad_df, MIN_DISPOSITION)
            errors = chk.check(
                dockerfile=d / "Dockerfile",
                disposition=d / "docs" / "engineering" / "NATIVE_KERNEL_DISPOSITION.md",
                compose=d / "docker-compose.deploy.yml",
                today=date(2026, 12, 15),
            )
            self.assertTrue(any("forbidden" in e for e in errors), errors)

    def test_promote_requires_feature_flag_marker(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            disp = MIN_DISPOSITION.replace("keep-opt-in	2027-03-15	bench", "promote	2027-03-15	bench", 1)
            self._write(d, MIN_DOCKERFILE, disp)
            errors = chk.check(
                dockerfile=d / "Dockerfile",
                disposition=d / "docs" / "engineering" / "NATIVE_KERNEL_DISPOSITION.md",
                compose=d / "docker-compose.deploy.yml",
                today=date(2026, 12, 15),
            )
            self.assertTrue(any("ARG MERIDIAN_NATIVE_KERNELS" in e for e in errors), errors)

    def test_compose_opt_in_flag_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            compose = "services:\n  gateway:\n    environment:\n      MERIDIAN_RUST_ROUTER: \"1\"\n"
            self._write(d, MIN_DOCKERFILE, MIN_DISPOSITION, compose)
            errors = chk.check(
                dockerfile=d / "Dockerfile",
                disposition=d / "docs" / "engineering" / "NATIVE_KERNEL_DISPOSITION.md",
                compose=d / "docker-compose.deploy.yml",
                today=date(2026, 12, 15),
            )
            self.assertTrue(any("MERIDIAN_RUST_ROUTER" in e for e in errors), errors)

    def test_overdue_sunset_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            disp = MIN_DISPOSITION.replace("2027-03-15	rdp", "2020-01-01	rdp")
            self._write(d, MIN_DOCKERFILE, disp)
            errors = chk.check(
                dockerfile=d / "Dockerfile",
                disposition=d / "docs" / "engineering" / "NATIVE_KERNEL_DISPOSITION.md",
                compose=d / "docker-compose.deploy.yml",
                today=date(2026, 12, 15),
            )
            self.assertTrue(any("rust_rdp_simplify" in e for e in errors), errors)


if __name__ == "__main__":
    unittest.main()