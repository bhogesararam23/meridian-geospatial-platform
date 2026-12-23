#!/usr/bin/env python3
"""Static reachability inventory for ``meridian/`` (#61).

Performs AST import analysis (including function-level imports) from configured
runtime entrypoints through the import graph. Reports modules unreachable from
those entrypoints, non-test importer counts, and last Git change dates.

Usage:
    python scripts/reachability_inventory.py              # summary on stdout
    python scripts/reachability_inventory.py --json       # full inventory
    python scripts/reachability_inventory.py --check      # CI gate + allowlist

Exit codes: 0 ok, 1 policy/check failure, 2 usage/IO error.
"""
from __future__ import annotations

import argparse
import ast
import json
import subprocess
import sys
from collections import defaultdict, deque
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MERIDIAN_ROOT = ROOT / "meridian"
DEFAULT_ALLOWLIST = Path(__file__).resolve().parent / "reachability_allowlist.txt"

# Entrypoints named in #61 (CLI, package main, uvicorn apps).
ENTRYPOINT_MODULES = (
    "meridian.__main__",
    "meridian.cli",
    "meridian.gateway.server",
    "meridian.search.server",
    "meridian.routing.server",
    "meridian.tile.server",
    "meridian.raster.server",
)

SCAN_ROOTS = (
    MERIDIAN_ROOT,
    ROOT / "tests",
    ROOT / "scripts",
    ROOT / "benchmarks",
)


@dataclass
class ImporterBuckets:
    test: list[str] = field(default_factory=list)
    script: list[str] = field(default_factory=list)
    benchmark: list[str] = field(default_factory=list)
    meridian: list[str] = field(default_factory=list)
    other: list[str] = field(default_factory=list)

    def non_test_count(self) -> int:
        return len(self.meridian) + len(self.script) + len(self.benchmark) + len(self.other)


def path_to_meridian_module(path: Path) -> str | None:
    try:
        rel = path.relative_to(MERIDIAN_ROOT)
    except ValueError:
        return None
    if rel.suffix != ".py":
        return None
    parts = list(rel.with_suffix("").parts)
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    if not parts:
        return "meridian"
    return "meridian." + ".".join(parts)


def module_to_path(mod: str) -> Path | None:
    if mod != "meridian" and not mod.startswith("meridian."):
        return None
    rest = mod[len("meridian") :].lstrip(".")
    if not rest:
        init = MERIDIAN_ROOT / "__init__.py"
        return init if init.is_file() else None
    parts = rest.split(".")
    modfile = MERIDIAN_ROOT.joinpath(*parts).with_suffix(".py")
    if modfile.is_file():
        return modfile
    init = MERIDIAN_ROOT.joinpath(*parts) / "__init__.py"
    if init.is_file():
        return init
    return None


def package_parts(current_module: str) -> list[str]:
    parts = current_module.split(".")
    mp = module_to_path(current_module)
    if mp and mp.name == "__init__.py":
        return parts
    return parts[:-1] if len(parts) > 1 else parts


def resolve_import_from(current_module: str, node: ast.ImportFrom) -> list[str]:
    level = node.level or 0
    if level == 0:
        if not node.module:
            return []
        base_parts = node.module.split(".")
    else:
        pkg = package_parts(current_module)
        if level > len(pkg):
            return []
        base_pkg = pkg[: len(pkg) - level + 1]
        if node.module:
            base_parts = base_pkg + node.module.split(".")
        else:
            base_parts = base_pkg

    base = ".".join(base_parts) if base_parts else "meridian"
    out: list[str] = []
    for alias in node.names:
        if alias.name == "*":
            out.append(base)
        else:
            out.append(f"{base}.{alias.name}")
    return out


def meridian_prefixes(name: str, known: set[str]) -> set[str]:
    if not name.startswith("meridian"):
        name = "meridian." + name.lstrip(".")
    parts = name.split(".")
    found: set[str] = set()
    for i in range(1, len(parts) + 1):
        cand = ".".join(parts[:i])
        if cand in known:
            found.add(cand)
    return found


def extract_meridian_targets(path: Path, current_module: str | None, known: set[str]) -> set[str]:
    try:
        src = path.read_text(encoding="utf-8")
        tree = ast.parse(src, filename=str(path))
    except (OSError, SyntaxError):
        return set()
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                found |= meridian_prefixes(alias.name, known)
        elif isinstance(node, ast.ImportFrom):
            # level == 0 absolute imports resolve without a current module
            # (scripts/, tests/, benchmarks/); relative imports need one.
            if node.level == 0 or current_module:
                for raw in resolve_import_from(current_module or "", node):
                    found |= meridian_prefixes(raw, known)
    return found


def classify_importer(rel_posix: str) -> str:
    if rel_posix.startswith("tests/"):
        return "test"
    if rel_posix.startswith("scripts/"):
        return "script"
    if rel_posix.startswith("benchmarks/"):
        return "benchmark"
    if rel_posix.startswith("meridian/"):
        return "meridian"
    return "other"


def build_module_index() -> dict[str, Path]:
    index: dict[str, Path] = {}
    for path in MERIDIAN_ROOT.rglob("*.py"):
        mod = path_to_meridian_module(path)
        if mod:
            index[mod] = path
    return index


def scan_importers(index: set[str]) -> dict[str, ImporterBuckets]:
    buckets: dict[str, ImporterBuckets] = defaultdict(ImporterBuckets)
    for root in SCAN_ROOTS:
        if not root.is_dir():
            continue
        for path in root.rglob("*.py"):
            rel = path.relative_to(ROOT).as_posix()
            current = path_to_meridian_module(path) if root == MERIDIAN_ROOT else None
            for tgt in extract_meridian_targets(path, current, index):
                kind = classify_importer(rel)
                getattr(buckets[tgt], kind if kind != "test" else "test")
                if kind == "test":
                    buckets[tgt].test.append(rel)
                elif kind == "script":
                    buckets[tgt].script.append(rel)
                elif kind == "benchmark":
                    buckets[tgt].benchmark.append(rel)
                elif kind == "meridian":
                    buckets[tgt].meridian.append(rel)
                else:
                    buckets[tgt].other.append(rel)
    return buckets


def reachable_from_entrypoints(index: dict[str, Path]) -> set[str]:
    known = set(index)
    seen: set[str] = set()
    queue: deque[str] = deque()
    for ep in ENTRYPOINT_MODULES:
        if ep in known:
            seen.add(ep)
            queue.append(ep)
    while queue:
        mod = queue.popleft()
        path = index[mod]
        for tgt in extract_meridian_targets(path, mod, known):
            if tgt not in seen:
                seen.add(tgt)
                queue.append(tgt)
    return seen


def count_loc(path: Path) -> int:
    try:
        return sum(1 for _ in path.read_text(encoding="utf-8").splitlines())
    except OSError:
        return 0


def git_last_changes() -> dict[str, str]:
    """Map posix repo-relative paths to last commit date (YYYY-MM-DD)."""
    try:
        proc = subprocess.run(
            [
                "git",
                "log",
                "--name-only",
                "--format=%cs",
                "--",
                "meridian",
            ],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return {}
    dates: dict[str, str] = {}
    current: str | None = None
    for line in (proc.stdout or "").splitlines():
        line = line.strip()
        if not line:
            continue
        if len(line) == 10 and line[4] == "-" and line[7] == "-":
            current = line
            continue
        if current and line not in dates:
            dates[line.replace("\\", "/")] = current
    return dates


def scan_dynamic_import_hits() -> list[dict[str, str]]:
    """Surface importlib / __import__ uses (informational, not reachability edges)."""
    hits: list[dict[str, str]] = []
    patterns = ("importlib", "__import__")
    for path in MERIDIAN_ROOT.rglob("*.py"):
        rel = path.relative_to(ROOT).as_posix()
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        for pat in patterns:
            if pat in text:
                hits.append({"module": rel, "pattern": pat})
                break
    return hits


def load_allowlist(path: Path) -> set[str]:
    if not path.is_file():
        raise FileNotFoundError(path)
    items: set[str] = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            items.add(line)
    return items


def build_inventory() -> dict:
    index = build_module_index()
    known = set(index)
    reachable = reachable_from_entrypoints(index)
    importers = scan_importers(known)

    total_loc = sum(count_loc(p) for p in index.values())
    reachable_loc = sum(count_loc(index[m]) for m in reachable)
    last_changes = git_last_changes()

    modules_out = []
    for mod in sorted(index):
        path = index[mod]
        rel = path.relative_to(ROOT).as_posix()
        imp = importers.get(mod, ImporterBuckets())
        unreachable = mod not in reachable
        modules_out.append(
            {
                "module": mod,
                "path": rel,
                "loc": count_loc(path),
                "last_change": last_changes.get(rel),
                "reachable_from_entrypoint": not unreachable,
                "non_test_importer_count": imp.non_test_count(),
                "test_importer_count": len(imp.test),
                "script_importer_count": len(imp.script),
                "benchmark_importer_count": len(imp.benchmark),
            }
        )

    unreachable = [m for m in modules_out if not m["reachable_from_entrypoint"]]
    orphan = [
        m
        for m in unreachable
        if m["non_test_importer_count"] == 0
    ]

    return {
        "generated_by": "scripts/reachability_inventory.py",
        "entrypoints": list(ENTRYPOINT_MODULES),
        "totals": {
            "module_count": len(index),
            "reachable_module_count": len(reachable),
            "unreachable_module_count": len(unreachable),
            "reachable_loc": reachable_loc,
            "unreachable_loc": total_loc - reachable_loc,
            "total_loc": total_loc,
            "unreachable_no_non_test_importer_count": len(orphan),
        },
        "dynamic_import_hints": scan_dynamic_import_hits(),
        "modules": modules_out,
    }


def run_check(allowlist_path: Path) -> int:
    inv = build_inventory()
    allow = load_allowlist(allowlist_path)
    known = {m["module"] for m in inv["modules"]}

    errors: list[str] = []
    stale = sorted(allow - known)
    if stale:
        errors.append(f"allowlist stale entries ({len(stale)}): {', '.join(stale[:8])}"
                      + (" ..." if len(stale) > 8 else ""))

    violations: list[str] = []
    for row in inv["modules"]:
        if row["reachable_from_entrypoint"]:
            continue
        if row["non_test_importer_count"] > 0:
            continue
        mod = row["module"]
        if mod not in allow:
            violations.append(mod)

    if violations:
        errors.append(
            f"unreachable modules with no non-test importers outside allowlist "
            f"({len(violations)}): {', '.join(violations[:12])}"
            + (" ..." if len(violations) > 12 else "")
        )

    if errors:
        for e in errors:
            print(e, file=sys.stderr)
        print(
            "Add justified exemptions to scripts/reachability_allowlist.txt or "
            "wire the module into a runtime entrypoint.",
            file=sys.stderr,
        )
        return 1

    print(
        json.dumps(
            {
                "ok": True,
                "allowlist_count": len(allow),
                "unreachable_orphans_allowed": len([
                    m["module"]
                    for m in inv["modules"]
                    if not m["reachable_from_entrypoint"]
                    and m["non_test_importer_count"] == 0
                ]),
            },
            indent=2,
        )
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="Print full JSON inventory")
    parser.add_argument(
        "--check",
        action="store_true",
        help="CI: fail when orphan unreachable modules are not allowlisted",
    )
    parser.add_argument(
        "--allowlist",
        type=Path,
        default=DEFAULT_ALLOWLIST,
        help="Allowlist file for --check (default: scripts/reachability_allowlist.txt)",
    )
    parser.add_argument(
        "--write-allowlist",
        type=Path,
        metavar="PATH",
        help="Rewrite allowlist with current orphan unreachable modules (maintenance)",
    )
    args = parser.parse_args(argv)

    if args.write_allowlist:
        inv = build_inventory()
        orphans = sorted(
            m["module"]
            for m in inv["modules"]
            if not m["reachable_from_entrypoint"] and m["non_test_importer_count"] == 0
        )
        header = (
            "# Unreachable from runtime entrypoints with no non-test importers.\n"
            f"# Regenerated {date.today().isoformat()} — review before committing.\n"
        )
        args.write_allowlist.write_text(
            header + "\n".join(orphans) + "\n",
            encoding="utf-8",
        )
        print(json.dumps({"wrote": str(args.write_allowlist), "count": len(orphans)}))
        return 0

    if args.check:
        try:
            return run_check(args.allowlist)
        except FileNotFoundError as exc:
            print(f"allowlist missing: {exc}", file=sys.stderr)
            return 2

    inv = build_inventory()
    if args.json:
        print(json.dumps(inv, indent=2))
        return 0

    t = inv["totals"]
    pct = (100.0 * t["reachable_loc"] / t["total_loc"]) if t["total_loc"] else 0.0
    print(
        f"Meridian reachability: {t['reachable_module_count']}/{t['module_count']} modules, "
        f"{t['reachable_loc']}/{t['total_loc']} LOC ({pct:.1f}% reachable)"
    )
    print(
        f"Unreachable: {t['unreachable_module_count']} modules "
        f"({t['unreachable_no_non_test_importer_count']} with no non-test importers)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())