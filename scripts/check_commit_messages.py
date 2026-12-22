#!/usr/bin/env python3
"""Warn (or optionally fail) when commit subjects lack type(TASK-ID): form.

Default is warn-only (exit 0) so historical main and in-flight work are not
blocked. Use --strict to exit 1 on violations. Never rewrites git history.

Examples:
  python scripts/check_commit_messages.py --range origin/main..HEAD
  python scripts/check_commit_messages.py --message "feat(GEO-0014): add fixture"
  python scripts/check_commit_messages.py --range HEAD~5..HEAD --strict
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from collections.abc import Iterable

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# type(TASK-ID): description
# TASK-ID: GEO-0001, GEO-C02, #64
SUBJECT_RE = re.compile(
    r"^(?P<type>docs|adr|fix|test|feat|refactor|chore|security|research)"
    r"\((?P<task>GEO-\d{4}|GEO-C\d{2}|#\d+)\): "
    r"(?P<desc>.+)$"
)

MERGE_RE = re.compile(r"^Merge\b")
PR_SUFFIX_RE = re.compile(r"\(#\d+\)\s*$")


def is_pr_commit_subject(subject: str) -> bool:
    """True when a commit on main looks like a PR merge/squash commit."""
    text = subject.strip()
    if not text:
        return False
    return bool(MERGE_RE.match(text) or PR_SUFFIX_RE.search(text))


def flag_non_pr_commits(
    subjects: Iterable[tuple[str, str]],
) -> tuple[int, list[str]]:
    """Report-only check flagging direct non-PR commits on main (#64)."""
    lines: list[str] = []
    flagged = 0
    total = 0
    for sha, subject in subjects:
        total += 1
        short = sha[:12] if sha else "-"
        if not is_pr_commit_subject(subject):
            flagged += 1
            lines.append(
                f"REPORT  {short}: direct non-PR commit on main (no (#N) suffix or Merge) -> {subject!r}"
            )
    lines.append(f"\nmain non-PR commit report: total={total} direct_non_pr={flagged}")
    return flagged, lines


def classify_subject(subject: str) -> str:
    """Return 'ok', 'merge', or 'bad'."""
    text = subject.strip()
    if not text:
        return "bad"
    if MERGE_RE.match(text):
        return "merge"
    if SUBJECT_RE.match(text):
        return "ok"
    return "bad"


def read_range_subjects(commit_range: str) -> list[tuple[str, str]]:
    out = subprocess.check_output(
        ["git", "log", "--format=%H%x09%s", commit_range],
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    rows: list[tuple[str, str]] = []
    for line in out.splitlines():
        if not line.strip():
            continue
        sha, _, subject = line.partition("\t")
        rows.append((sha.strip(), subject.strip()))
    return rows


def format_report(
    subjects: Iterable[tuple[str, str]],
    *,
    strict: bool,
) -> tuple[int, list[str]]:
    """Return (bad_count, log lines)."""
    lines: list[str] = []
    bad = 0
    ok = 0
    merges = 0
    for sha, subject in subjects:
        kind = classify_subject(subject)
        short = sha[:12] if sha else "-"
        if kind == "ok":
            ok += 1
            continue
        if kind == "merge":
            merges += 1
            lines.append(f"SKIP  merge commit {short}: {subject}")
            continue
        bad += 1
        prefix = "FAIL" if strict else "WARN"
        lines.append(
            f"{prefix}  {short}: subject lacks type(TASK-ID): form → {subject!r}"
        )
    lines.append(
        f"\nchecked: ok={ok} warn_or_fail={bad} merge_skipped={merges} strict={strict}"
    )
    if bad and not strict:
        lines.append(
            "commit-message hygiene: warnings only "
            "(see docs/process/COMMIT_AND_TASK_HYGIENE.md). "
            "Re-run with --strict locally if desired; do not rewrite published history."
        )
    return bad, lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--range",
        dest="commit_range",
        help="git revision range (e.g. origin/main..HEAD)",
    )
    parser.add_argument(
        "--message",
        action="append",
        default=[],
        help="check a single subject (repeatable); skips git",
    )
    parser.add_argument(
        "--pr-title",
        dest="pr_title",
        help="check a pull request title (may be combined with --range)",
    )
    parser.add_argument(
        "--report-non-pr-main",
        action="store_true",
        help="report-only mode: flag direct commits on main without (#N) PR suffix (exits 0)",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="exit 1 when any subject is non-conforming",
    )
    args = parser.parse_args(argv)

    if args.message and args.commit_range:
        print("FAIL  use either --message or --range, not both", file=sys.stderr)
        return 2
    if not args.message and not args.commit_range and not args.pr_title:
        print("FAIL  provide --range, --message, or --pr-title", file=sys.stderr)
        return 2

    subjects: list[tuple[str, str]] = []
    if args.pr_title:
        subjects.append(("PR-TITLE", args.pr_title))
    if args.message:
        subjects.extend(("", m) for m in args.message)
    elif args.commit_range:
        try:
            subjects.extend(read_range_subjects(args.commit_range))
        except (OSError, subprocess.CalledProcessError) as exc:
            print(f"FAIL  git log failed: {exc}", file=sys.stderr)
            return 2

    if not subjects:
        print("ok  no commits in range")
        return 0

    if args.report_non_pr_main:
        _, lines = flag_non_pr_commits(subjects)
        for line in lines:
            print(line)
        return 0

    bad, lines = format_report(subjects, strict=args.strict)
    for line in lines:
        print(line)
    if args.strict and bad:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
