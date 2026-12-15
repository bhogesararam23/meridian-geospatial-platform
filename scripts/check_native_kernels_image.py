#!/usr/bin/env python3
"""Assert product image policy for experimental Rust/Go kernels (ADR-0019 / #63).

Fails when:
- Dockerfile installs Rust/Go toolchains or copies native binaries into the
  default runtime image while no component is disposition ``promote``;
- Dockerfile lacks an explicit ADR-0019 exclusion marker;
- deploy compose enables native opt-in env flags;
- disposition table is missing, malformed, or has ``promote`` without a
  Dockerfile feature-flag marker;
- a ``sunset`` delete-by date is past and the row was not amended.

Stdlib-only. Run: python scripts/check_native_kernels_image.py
"""
from __future__ import annotations

import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCKERFILE = ROOT / "Dockerfile"
DISPOSITION = ROOT / "docs" / "engineering" / "NATIVE_KERNEL_DISPOSITION.md"
DEPLOY_COMPOSE = ROOT / "docker-compose.deploy.yml"

VALID = frozenset({"promote", "keep-opt-in", "sunset"})
EXCLUSION_MARKERS = (
    "ADR-0019",
    "native kernels are experimental",
    "excludes Rust/Go",
)
# Patterns that imply the default product image ships or builds natives.
FORBIDDEN_RUNTIME = [
    re.compile(r"(?i)^\s*FROM\s+rust\b"),
    re.compile(r"(?i)^\s*FROM\s+golang\b"),
    re.compile(r"(?i)\brustc\b"),
    re.compile(r"(?i)\bcargo\s+(build|install|test)\b"),
    re.compile(r"(?i)\bgo\s+(build|install)\b"),
    re.compile(r"(?i)COPY\s+.*\bnative/(rust|go)\b"),
    re.compile(r"(?i)COPY\s+.*\bmeridian-geo\b"),
    re.compile(r"(?i)COPY\s+.*\bmeridian-acquire\b"),
]
# Promote requires a real Dockerfile instruction (not merely a comment).
PROMOTE_ARG_RE = re.compile(r"(?im)^\s*ARG\s+MERIDIAN_NATIVE_KERNELS\b")
OPT_IN_ENV = (
    "MERIDIAN_RUST_ROUTER",
    "MERIDIAN_RUST_ROUTER_ALT",
    "MERIDIAN_ACQUIRE_USE_GO",
)

ROW_RE = re.compile(
    r"^([A-Za-z0-9_]+)\t(promote|keep-opt-in|sunset)\t(\d{4}-\d{2}-\d{2})\t(.+)$"
)



def parse_disposition_file(path: Path) -> list[tuple[str, str, date, str]]:
    text = path.read_text(encoding="utf-8")
    marker = "## Machine-readable rows (CI)"
    if marker not in text:
        raise ValueError(f"{path.as_posix()} missing {marker!r} section")
    after = text.split(marker, 1)[1]
    # Collect tab-separated rows until the next markdown heading.
    rows: list[tuple[str, str, date, str]] = []
    for line in after.splitlines():
        if line.startswith("## "):
            break
        m = ROW_RE.match(line.strip())
        if not m:
            continue
        comp, disp, day, evidence = m.groups()
        if disp not in VALID:
            raise ValueError(f"invalid disposition {disp!r} for {comp}")
        rows.append((comp, disp, date.fromisoformat(day), evidence.strip()))
    if not rows:
        raise ValueError("disposition table has zero machine-readable rows")
    return rows


def dockerfile_violations(text: str, has_promote: bool) -> list[str]:
    bad: list[str] = []
    lowered = text
    if not any(m.lower() in lowered.lower() for m in EXCLUSION_MARKERS):
        bad.append(
            "Dockerfile must cite ADR-0019 / experimental native-kernel exclusion"
        )
    if has_promote:
        non_comment = "\n".join(
            ln for ln in text.splitlines() if not ln.strip().startswith("#")
        )
        if not PROMOTE_ARG_RE.search(non_comment):
            bad.append(
                "disposition has promote rows but Dockerfile lacks "
                "ARG MERIDIAN_NATIVE_KERNELS feature-flag instruction"
            )
        return bad
    for i, line in enumerate(text.splitlines(), 1):
        # Comments may mention cargo/go in exclusion prose; only flag instructions.
        stripped = line.strip()
        if stripped.startswith("#"):
            continue
        for pat in FORBIDDEN_RUNTIME:
            if pat.search(line):
                bad.append(f"Dockerfile:{i}: forbidden while no promote: {stripped}")
                break
    return bad


def compose_opt_in_violations(text: str) -> list[str]:
    bad: list[str] = []
    for key in OPT_IN_ENV:
        # Match KEY=1 / KEY: "1" / KEY: 1 style enables.
        if re.search(
            rf"(?im){re.escape(key)}\s*[=:]\s*[\"']?(?:1|true|yes|on)[\"']?",
            text,
        ):
            bad.append(
                f"docker-compose.deploy.yml enables {key}; product default must keep natives off"
            )
    return bad


def sunset_overdue(rows: list[tuple[str, str, date, str]], today: date) -> list[str]:
    bad: list[str] = []
    for comp, disp, day, _ in rows:
        if disp == "sunset" and day < today:
            bad.append(
                f"sunset component {comp!r} delete-by {day.isoformat()} is past; "
                "delete the code or amend ADR-0019 / disposition date"
            )
    return bad


def check(
    *,
    dockerfile: Path = DOCKERFILE,
    disposition: Path = DISPOSITION,
    compose: Path = DEPLOY_COMPOSE,
    today: date | None = None,
) -> list[str]:
    errors: list[str] = []
    if not dockerfile.is_file():
        return [f"missing {dockerfile.as_posix()}"]
    if not disposition.is_file():
        return [f"missing {disposition.as_posix()}"]
    try:
        rows = parse_disposition_file(disposition)
    except ValueError as exc:
        return [str(exc)]
    has_promote = any(d == "promote" for _, d, _, _ in rows)
    errors.extend(dockerfile_violations(dockerfile.read_text(encoding="utf-8"), has_promote))
    if compose.is_file():
        errors.extend(compose_opt_in_violations(compose.read_text(encoding="utf-8")))
    errors.extend(sunset_overdue(rows, today or date.today()))
    return errors


def main(argv: list[str] | None = None) -> int:
    _ = argv  # reserved
    errors = check()
    if errors:
        for msg in errors:
            print(f"FAIL  {msg}")
        print(f"\n{len(errors)} native-kernel image policy violation(s)")
        return 1
    print("OK  native kernels excluded from product image (ADR-0019); disposition valid")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())