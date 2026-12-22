#!/usr/bin/env python3
"""Deterministic documentation checks for the Meridian repo.

Local, stdlib-only. Run: python scripts/check_docs.py
Exit 0 = pass, 1 = failures. Does NOT check external URLs (network checks are CI-only if ever added).
"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent.parent
errors: list[str] = []
warnings: list[str] = []

MD_LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)[^)]*\)")
ADR_REF = re.compile(r"\bADR-(\d{4})\b")
ADR_FILE = re.compile(r"ADR-(\d{4})-[a-z0-9-]+\.md")

REQUIRED_FILES = [
    "README.md", "AGENTS.md", "PROJECT_STATUS.md", "CONTRIBUTING.md",
    "SECURITY.md", "docs/roadmap/ROADMAP.md",
    "decisions/adr/README.md",
    "docs/templates/HANDOFF_TEMPLATE.md",
    "docs/templates/DATASET_CARD_TEMPLATE.md",
]

VALID_TASK_STATUSES = {
    "proposed", "in_progress", "implemented", "verified", "merged",
    "blocked", "deferred", "cancelled",
}


def rel(p: Path) -> str:
    return p.relative_to(ROOT).as_posix()


def all_markdown():
    for p in sorted(ROOT.rglob("*.md")):
        if ".git" in p.parts or "node_modules" in p.parts:
            continue
        yield p


def check_required():
    for f in REQUIRED_FILES:
        if not (ROOT / f).exists():
            errors.append(f"required file missing: {f}")
    if not any((ROOT / name).exists() for name in ("LICENSE", "LICENCE", "COPYING")):
        warnings.append(
            "no root LICENSE file; docs/licensing/SOFTWARE.md records the gap. "
            "Do not invent a licence in this check.")


def check_links():
    for md in all_markdown():
        text = md.read_text(encoding="utf-8", errors="replace")
        for m in MD_LINK.finditer(text):
            target = m.group(1).strip("<>")
            if target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            path_part = target.split("#", 1)[0]
            if not path_part:
                continue
            resolved = (md.parent / path_part).resolve()
            try:
                resolved.relative_to(ROOT)
            except ValueError:
                continue  # link escapes repo — flag separately? just warn
                warnings.append(f"{rel(md)}: link escapes repo root: {target}")
                continue
            if not resolved.exists():
                errors.append(f"{rel(md)}: broken relative link -> {target}")


def check_adr_refs():
    adr_dir = ROOT / "decisions" / "adr"
    existing = set()
    for f in adr_dir.glob("ADR-*.md"):
        m = ADR_FILE.match(f.name)
        if m:
            existing.add(m.group(1))
    if not existing:
        return
    for md in all_markdown():
        if md.parent == adr_dir:
            continue
        text = md.read_text(encoding="utf-8", errors="replace")
        for m in ADR_REF.finditer(text):
            if m.group(1) not in existing:
                errors.append(f"{rel(md)}: references {m.group(0)} but no such ADR file")


# --- ADR header checks (#40) -------------------------------------------------
# Canonical header: `- **Status:** <one vocabulary word>` bullet, with optional
# `- **Scope:**` for qualifiers. Vocabulary is parsed from decisions/adr/README.md.

ADR_STATUS_LINE_ANY = re.compile(
    r"^\s*(?:-\s*)?(?:\*\*)?Status(?:\*\*)?\s*:", re.IGNORECASE
)
ADR_STATUS_LINE_CANON = re.compile(r"^- \*\*Status:\*\*\s*(\S+)\s*$")
ADR_VOCAB_LINE = re.compile(r"(?m)^- \*\*([a-z][a-z-]*)\*\*\s*—")
ADR_OWNER_LINE = re.compile(r"(?m)^- \*\*Decision owner:\*\*\s*(.+?)\s*$")
ADR_FALLBACK_VOCAB = {
    "proposed", "accepted", "deferred", "rejected", "superseded", "deprecated",
}


def adr_status_vocab(adr_dir: Path) -> set[str]:
    """Parse the status vocabulary bullets from decisions/adr/README.md."""
    readme = adr_dir / "README.md"
    if not readme.exists():
        return set()
    text = readme.read_text(encoding="utf-8", errors="replace")
    return set(ADR_VOCAB_LINE.findall(text))


def check_adr_headers(root: Path = ROOT) -> list[str]:
    """Enforce the single ADR header format, README status vocabulary, and the
    rule that `accepted` ADRs name an authority in `Decision owner`."""
    errs: list[str] = []
    adr_dir = root / "decisions" / "adr"
    if not adr_dir.is_dir():
        return errs
    vocab = adr_status_vocab(adr_dir)
    if not vocab:
        errs.append(
            "decisions/adr/README.md: could not parse status vocabulary "
            "(expected '- **<word>** —' bullets)"
        )
        vocab = set(ADR_FALLBACK_VOCAB)
    for f in sorted(adr_dir.glob("ADR-*.md")):
        rel = f.relative_to(root).as_posix()
        text = f.read_text(encoding="utf-8", errors="replace")
        status_lines = [
            line for line in text.splitlines() if ADR_STATUS_LINE_ANY.match(line)
        ]
        canon = [l for l in status_lines if ADR_STATUS_LINE_CANON.match(l)]
        for line in status_lines:
            if not line.startswith("- **Status:**"):
                errs.append(
                    f"{rel}: Status line must use the '- **Status:** <word>' "
                    f"bullet format: {line.strip()[:100]}"
                )
            elif not ADR_STATUS_LINE_CANON.match(line):
                errs.append(
                    f"{rel}: Status value must be a single vocabulary word; "
                    f"move qualifiers to a '- **Scope:**' field: {line.strip()[:100]}"
                )
        if len(canon) != 1:
            errs.append(
                f"{rel}: expected exactly one canonical '- **Status:**' line, "
                f"found {len(canon)}"
            )
            continue
        status = ADR_STATUS_LINE_CANON.match(canon[0]).group(1)
        if status not in vocab:
            errs.append(
                f"{rel}: status '{status}' not in vocabulary "
                f"{sorted(vocab)} (see decisions/adr/README.md)"
            )
        if status == "accepted":
            om = ADR_OWNER_LINE.search(text)
            owner = om.group(1).strip() if om else ""
            if not owner or "pending" in owner.lower():
                errs.append(
                    f"{rel}: accepted ADR must name its authority in "
                    f"'- **Decision owner:**' (found: {owner or 'missing'})"
                )
    return errs


# Accepts `Status: x`, `**Status:** x`, `**Status**: x`, optional note after em dash.
TASK_STATUS_LINE = re.compile(
    r"(?m)^\s*(?:\*\*)?Status(?:\*\*)?\s*:\s*(?:\*\*)?\s*`?([a-z_]+)`?"
)


def check_task_statuses():
    tasks_root = ROOT / "tasks"
    if not tasks_root.exists():
        return
    for task_md in tasks_root.rglob("TASK.md"):
        text = task_md.read_text(encoding="utf-8", errors="replace")
        m = TASK_STATUS_LINE.search(text)
        if not m:
            errors.append(
                f"{rel(task_md)}: missing required Status line "
                f"(allowed: {sorted(VALID_TASK_STATUSES)})"
            )
            continue
        status = m.group(1)
        if status not in VALID_TASK_STATUSES:
            errors.append(
                f"{rel(task_md)}: status '{status}' not in "
                f"{sorted(VALID_TASK_STATUSES)}"
            )


def check_project_status_stale_phrases():
    """Fail closed on known stale claims that previously drifted on main."""
    path = ROOT / "PROJECT_STATUS.md"
    if not path.exists():
        return
    text = path.read_text(encoding="utf-8", errors="replace")
    if "pending final CI" in text:
        errors.append(
            "PROJECT_STATUS.md: stale phrase 'pending final CI' "
            "(GEO-0010 CI is no longer pending)"
        )
    for branch in (
        "task/GEO-0011-global-expansion",
        "task/GEO-0011-m9-remaining",
    ):
        # Allow historical mention only when clearly marked merged/checkpoint.
        if branch in text and "merged" not in text.lower():
            errors.append(
                f"PROJECT_STATUS.md: mentions branch '{branch}' without merge context"
            )


def check_handoff_fields():
    tmpl = ROOT / "docs" / "templates" / "HANDOFF_TEMPLATE.md"
    if not tmpl.exists():
        return
    text = tmpl.read_text(encoding="utf-8", errors="replace")
    for field in ["HEAD", "SHA", "branch", "Files changed", "next"]:
        if field.lower() not in text.lower():
            errors.append(f"handoff template missing expected field '{field}'")


MIB = 1024 * 1024
ALLOW_OVERSIZE_EXACT = frozenset({
    "docs/api/openapi.json",
})
ALLOW_OVERSIZE_PREFIXES = (
    "benchmarks/results/",
)


def oversized_tracked_paths(
        entries: list[tuple[str, int]],
        *,
        limit: int = MIB,
        allow_exact: frozenset[str] | None = None,
        allow_prefixes: tuple[str, ...] | None = None,
) -> list[tuple[str, int]]:
    """Return (path, size) for tracked files over ``limit`` outside the allowlist."""
    exact = allow_exact if allow_exact is not None else ALLOW_OVERSIZE_EXACT
    prefixes = allow_prefixes if allow_prefixes is not None else ALLOW_OVERSIZE_PREFIXES
    bad: list[tuple[str, int]] = []
    for path, size in entries:
        relpath = path.replace("\\", "/")
        if relpath in exact:
            continue
        if any(relpath.startswith(p) for p in prefixes):
            continue
        if int(size) > int(limit):
            bad.append((relpath, int(size)))
    return bad


def check_tracked_file_sizes():
    import subprocess
    try:
        out = subprocess.check_output(
            ["git", "ls-files", "-z"], cwd=ROOT, timeout=60)
    except (OSError, subprocess.CalledProcessError) as exc:
        errors.append(f"git ls-files failed: {exc}")
        return
    entries: list[tuple[str, int]] = []
    for raw in out.split(b"\0"):
        if not raw:
            continue
        relpath = raw.decode("utf-8", errors="replace")
        p = ROOT / relpath
        try:
            size = p.stat().st_size
        except OSError:
            continue
        entries.append((relpath.replace("\\", "/"), size))
    for relpath, size in oversized_tracked_paths(entries):
        errors.append(
            f"tracked file exceeds 1 MiB ({size} bytes): {relpath}")


def check_placeholders():
    for md in all_markdown():
        if "templates" in md.parts:
            continue
        text = md.read_text(encoding="utf-8", errors="replace")
        for i, line in enumerate(text.splitlines(), 1):
            if "TBD" in line or "TODO" in line or "FIXME" in line:
                warnings.append(f"{rel(md)}:{i}: unresolved marker: {line.strip()[:80]}")


TEST_MODE_DOCS = (
    "README.md",
    "CONTRIBUTING.md",
    "docs/public/GETTING_STARTED.md",
)
REQUIRED_TEST_MODE_ENV_VARS = (
    "MERIDIAN_PG_OPTIONAL",
    "MERIDIAN_REQUIRE_DB",
)


def check_test_mode_docs(root: Path = ROOT) -> list[str]:
    """Ensure contributor docs document offline and CI DB test env vars (#147)."""
    errs: list[str] = []
    for relpath in TEST_MODE_DOCS:
        p = root / relpath
        if not p.exists():
            errs.append(f"test-mode doc missing: {relpath}")
            continue
        text = p.read_text(encoding="utf-8", errors="replace")
        for var in REQUIRED_TEST_MODE_ENV_VARS:
            if var not in text:
                errs.append(f"{relpath}: missing documentation of {var}")
    return errs


def main():
    check_required()
    check_links()
    check_adr_refs()
    errors.extend(check_adr_headers())
    check_task_statuses()
    check_project_status_stale_phrases()
    check_handoff_fields()
    errors.extend(check_test_mode_docs())
    check_placeholders()
    check_tracked_file_sizes()
    for w in warnings:
        print(f"WARN  {w}")
    for e in errors:
        print(f"FAIL  {e}")
    print(f"\n{len(errors)} error(s), {len(warnings)} warning(s)")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
