#!/usr/bin/env python3
"""Fail if deploy compose publishes non-loopback host ports except ``web``.

Used by provider-quality's compose-config job (#65). Accepts either
``docker compose config --format json`` output or the compose YAML path.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

LOOPBACK = {"127.0.0.1", "::1", "localhost"}
# Only ``web`` may publish a non-loopback host port (public nginx origin).
PUBLIC_SERVICE = "web"


def _host_from_long_syntax(item: dict) -> str | None:
    published = item.get("published")
    if published in (None, "", 0):
        return None
    host_ip = str(item.get("host_ip") or item.get("host_ip".replace("_", "")) or "")
    # Compose JSON uses host_ip; empty means 0.0.0.0
    return host_ip or "0.0.0.0"  # noqa: S104 # nosec B104 — detection sentinel, not a socket bind


def violations_from_compose_json(doc: dict) -> list[str]:
    """Return human-readable violations for a compose-config JSON document."""
    services = doc.get("services") or {}
    bad: list[str] = []
    for name, svc in services.items():
        if not isinstance(svc, dict):
            continue
        for item in svc.get("ports") or []:
            if isinstance(item, str):
                host = _host_from_short_syntax(item)
                published = True
            elif isinstance(item, dict):
                host = _host_from_long_syntax(item)
                published = host is not None
            else:
                continue
            if not published:
                continue
            if name == PUBLIC_SERVICE:
                continue
            if host in LOOPBACK:
                continue
            bad.append(
                f"service {name!r} publishes a non-loopback host port "
                f"(host_ip={host!r}); only {PUBLIC_SERVICE!r} may do that"
            )
    return bad


def _host_from_short_syntax(spec: str) -> str | None:
    """Parse Compose short port syntax ``[host:]hostPort:containerPort``.

    Host ports may interpolate env defaults such as
    ``127.0.0.1:${MERIDIAN_TILE_PORT:-8787}:8787`` (extra colons inside
    ``${...}``), so we do not split naively.
    """
    text = spec.strip().strip('"').strip("'")
    if text.startswith("127.0.0.1:") or text.startswith("127.0.0.1$"):
        return "127.0.0.1"
    if text.startswith("localhost:"):
        return "localhost"
    if text.startswith("::1:") or text.startswith("[::1]"):
        return "::1"
    # Strip ${VAR:-default} so remaining colons are host/port separators.
    stripped = re.sub(r"\$\{[^}]+\}", "X", text)
    parts = stripped.split(":")
    if len(parts) >= 3:
        return parts[0] or "0.0.0.0"  # noqa: S104 # nosec B104 — detection sentinel, not a socket bind
    if len(parts) == 2:
        return "0.0.0.0"  # noqa: S104 # nosec B104 — detection sentinel, not a socket bind
    return "0.0.0.0"  # noqa: S104 # nosec B104 — detection sentinel, not a socket bind


def violations_from_compose_yaml(text: str) -> list[str]:
    """Conservative scan of compose YAML ``ports:`` lists (no full YAML parser)."""
    bad: list[str] = []
    current: str | None = None
    in_ports = False
    ports_indent = 0
    for line in text.splitlines():
        m = re.match(r"^  ([A-Za-z0-9._-]+):\s*$", line)
        if m:
            current = m.group(1)
            in_ports = False
            continue
        if current is None:
            continue
        if re.match(r"^    ports:\s*$", line):
            in_ports = True
            ports_indent = 4
            continue
        if in_ports:
            if line.strip() == "" or line.strip().startswith("#"):
                continue
            indent = len(line) - len(line.lstrip(" "))
            if indent <= ports_indent and not line.lstrip().startswith("-"):
                in_ports = False
                continue
            mm = re.search(r"-\s+[\"']?([^\"']+)[\"']?\s*$", line)
            if not mm:
                continue
            spec = mm.group(1)
            host = _host_from_short_syntax(spec)
            if current == PUBLIC_SERVICE:
                continue
            if host in LOOPBACK:
                continue
            if host is None:
                continue
            bad.append(
                f"service {current!r} publishes a non-loopback host port "
                f"({spec!r}); only {PUBLIC_SERVICE!r} may do that"
            )
    return bad


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        path = Path("docker-compose.deploy.yml")
        text = path.read_text(encoding="utf-8")
        bad = violations_from_compose_yaml(text)
    else:
        raw = Path(args[0]).read_text(encoding="utf-8")
        if raw.lstrip().startswith("{"):
            bad = violations_from_compose_json(json.loads(raw))
        else:
            bad = violations_from_compose_yaml(raw)
    for msg in bad:
        print(f"FAIL  {msg}")
    if bad:
        print(f"\n{len(bad)} host-port violation(s)")
        return 1
    print("OK  deploy host ports: only web may bind non-loopback")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
