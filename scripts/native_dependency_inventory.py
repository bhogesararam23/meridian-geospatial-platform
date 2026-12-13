#!/usr/bin/env python3
"""Inventory native/third-party deps for SBOM prep (no root licence invent).

Reads Cargo.toml / go.mod / package.json manifests that exist in-tree.
Does not claim SPDX for Meridian itself — see docs/licensing/SOFTWARE.md.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def cargo_deps(path: Path) -> list[dict]:
    text = path.read_text(encoding="utf-8")
    deps = []
    in_deps = False
    for line in text.splitlines():
        if line.strip().startswith("[dependencies]"):
            in_deps = True
            continue
        if line.strip().startswith("[") and in_deps:
            break
        if not in_deps:
            continue
        m = re.match(r'^([A-Za-z0-9_-]+)\s*=\s*"([^"]+)"', line.strip())
        if m:
            deps.append({"name": m.group(1), "version": m.group(2),
                         "ecosystem": "crates.io", "manifest": str(path.relative_to(ROOT))})
            continue
        m = re.match(r'^([A-Za-z0-9_-]+)\s*=\s*\{[^}]*version\s*=\s*"([^"]+)"', line.strip())
        if m:
            deps.append({"name": m.group(1), "version": m.group(2),
                         "ecosystem": "crates.io", "manifest": str(path.relative_to(ROOT))})
    return deps


def go_deps(path: Path) -> list[dict]:
    text = path.read_text(encoding="utf-8")
    deps = []
    for line in text.splitlines():
        m = re.match(r'^\s*(require\s+)?([^\s]+)\s+v([0-9][^\s]*)', line)
        if not m:
            continue
        name = m.group(2)
        if name in ("module", "go") or name.startswith("github.com/bhogesararam23/"):
            # Skip std meta and in-repo replace targets for external inventory.
            if "bhogesararam23" in name:
                deps.append({
                    "name": name, "version": m.group(3),
                    "ecosystem": "go-local", "manifest": str(path.relative_to(ROOT)),
                })
            continue
        deps.append({"name": name, "version": m.group(3),
                     "ecosystem": "go", "manifest": str(path.relative_to(ROOT))})
    return deps


def pip_deps(path: Path) -> list[dict]:
    deps = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or line.startswith("-"):
            continue
        name = re.split(r'[<>=!~\[]', line, maxsplit=1)[0].strip()
        ver = line[len(name):].strip() or "*"
        deps.append({
            "name": name, "version": ver, "ecosystem": "pypi",
            "manifest": str(path.relative_to(ROOT)),
        })
    return deps


def main() -> int:
    items: list[dict] = []
    for p in ROOT.glob("native/rust/**/Cargo.toml"):
        items.extend(cargo_deps(p))
    for p in ROOT.glob("native/go/**/go.mod"):
        items.extend(go_deps(p))
    for req in ("requirements.txt", "requirements-raster.txt",
                "requirements-bench.txt"):
        p = ROOT / req
        if p.is_file():
            items.extend(pip_deps(p))
    for candidate in (
        ROOT / "web" / "package.json",
        ROOT / "renderer" / "package.json",
        ROOT / "frontend" / "package.json",
        ROOT / "apps" / "web" / "package.json",
    ):
        if candidate.is_file():
            data = json.loads(candidate.read_text(encoding="utf-8"))
            for section in ("dependencies", "devDependencies"):
                for name, ver in (data.get(section) or {}).items():
                    items.append({
                        "name": name, "version": str(ver),
                        "ecosystem": "npm", "section": section,
                        "manifest": str(candidate.relative_to(ROOT)),
                    })
            break
    for dep in items:
        enrich_registry_urls(dep)
    out = {
        "note": (
            "Inventory only. Meridian root software licence undecided. "
            "registry_url / docs_url are lookup aids — not SPDX grants."
        ),
        "count": len(items),
        "dependencies": items,
    }
    path = ROOT / "docs/licensing/NATIVE_DEPENDENCY_INVENTORY.json"
    path.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"count": out["count"], "path": str(path.relative_to(ROOT))}, indent=2))
    return 0


def enrich_registry_urls(dep: dict) -> None:
    """Attach upstream registry/docs URLs for licence review (not SPDX)."""
    name = dep.get("name") or ""
    eco = dep.get("ecosystem") or ""
    if eco == "crates.io":
        dep["registry_url"] = f"https://crates.io/crates/{name}"
        dep["docs_url"] = f"https://docs.rs/{name}"
    elif eco == "pypi":
        # Strip extras markers like "[binary]" from PyPI project slug.
        slug = name.split("[", 1)[0].strip()
        if slug:
            dep["registry_url"] = f"https://pypi.org/project/{slug}/"
    elif eco == "go":
        dep["registry_url"] = f"https://pkg.go.dev/{name}"
    elif eco == "npm":
        dep["registry_url"] = f"https://www.npmjs.com/package/{name}"
    elif eco == "go-local":
        dep["registry_url"] = None
        dep["note"] = "in-repo Go module; not an upstream package"


if __name__ == "__main__":
    raise SystemExit(main())
