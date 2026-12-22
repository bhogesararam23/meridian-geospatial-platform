#!/usr/bin/env python3
"""Fail CI when PostGIS-backed tests did not execute (issue #24)."""
from __future__ import annotations

import os
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Keep in sync with tests/conftest.py MERIDIAN_DB_TEST_MODULES.
from tests.conftest import MERIDIAN_DB_TEST_MODULES  # noqa: E402

MIN_DB_TESTS_PASSED = int(os.environ.get("MERIDIAN_MIN_DB_TESTS_PASSED", "200"))

_FORBIDDEN_SKIP_MARKERS = (
    "PostGIS not available",
    "PostGIS required",
)

_ALLOWED_SKIP_MARKERS = (
    "no S3/MinIO",
    "binary not built",
    "meridian-acquire not built",
    "meridian-acquire binary not built",
    "meridian-hash binary not built",
    "meridian-geo release binary not built",
    "DE package/mrgbin missing",
    "DE package missing",
    "MERIDIAN_GEO_BIN",
    "botocore is not installed",
)


def main() -> int:
    if os.environ.get("MERIDIAN_REQUIRE_DB", "").strip() != "1":
        return 0

    junit_path = Path(sys.argv[1] if len(sys.argv) > 1 else "pytest-junit.xml")
    if not junit_path.is_file():
        print(f"ci_assert_db_tests_ran: missing junit file {junit_path}", file=sys.stderr)
        return 2

    # Local CI-generated pytest JUnit XML (not untrusted external input).
    root = ET.parse(junit_path).getroot()  # nosec B314  # noqa: S314 — local CI JUnit only
    db_passed = 0
    db_skipped = 0
    bad_skips: list[str] = []

    for case in root.iter("testcase"):
        classname = case.attrib.get("classname", "")
        name = case.attrib.get("name", "")
        module = classname.rsplit(".", 1)[-1] if classname else ""
        if not module.startswith("test_"):
            parts = classname.split(".")
            for part in parts:
                if part.startswith("test_"):
                    module = part
                    break

        skipped = case.find("skipped")
        if skipped is not None:
            message = skipped.attrib.get("message", "") or (skipped.text or "")
            if any(m in message for m in _FORBIDDEN_SKIP_MARKERS):
                bad_skips.append(f"{classname}.{name}: {message}")
            elif module in MERIDIAN_DB_TEST_MODULES:
                db_skipped += 1
                bad_skips.append(
                    f"DB module skipped when MERIDIAN_REQUIRE_DB=1: "
                    f"{classname}.{name}: {message}"
                )
            elif not any(m in message for m in _ALLOWED_SKIP_MARKERS):
                bad_skips.append(f"unexpected skip: {classname}.{name}: {message}")
            continue

        if module in MERIDIAN_DB_TEST_MODULES and case.find("failure") is None:
            db_passed += 1

    if bad_skips:
        print("ci_assert_db_tests_ran: forbidden or unexpected skips:", file=sys.stderr)
        for line in bad_skips[:20]:
            print(f"  - {line}", file=sys.stderr)
        if len(bad_skips) > 20:
            print(f"  ... and {len(bad_skips) - 20} more", file=sys.stderr)
        return 1

    if db_passed < MIN_DB_TESTS_PASSED:
        print(
            f"ci_assert_db_tests_ran: only {db_passed} PostGIS-backed tests passed "
            f"(need >= {MIN_DB_TESTS_PASSED})",
            file=sys.stderr,
        )
        return 1

    print(
        f"ci_assert_db_tests_ran: OK — {db_passed} PostGIS-backed tests passed, "
        f"{db_skipped} skipped"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())