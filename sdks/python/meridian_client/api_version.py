"""API version negotiation helpers for the Meridian Python SDK.

Clients declare a preferred major version and parse server capability
documents. Does not invent endpoints or enable unreleased APIs.
"""
from __future__ import annotations

from typing import Mapping, Sequence

SUPPORTED_MAJORS = (1,)
DEFAULT_MAJOR = 1


def accept_headers(
        *,
        major: int = DEFAULT_MAJOR,
        media: str = "application/json",
) -> dict:
    """Headers declaring the client's preferred API major version."""
    if int(major) not in SUPPORTED_MAJORS:
        raise ValueError(
            f"unsupported API major {major}; supported={list(SUPPORTED_MAJORS)}")
    return {
        "Accept": media,
        "Accept-Version": str(int(major)),
        "X-Meridian-Client-Version": f"python-sdk/{major}",
    }


def parse_server_versions(capabilities: Mapping) -> dict:
    """Extract version fields from a ``/v1/system/capabilities``-like doc.

    Missing fields ⇒ incomplete — never assumed current.
    """
    if not isinstance(capabilities, Mapping):
        return {
            "ok": False,
            "reason": "capabilities must be a mapping",
            "supported_majors": [],
        }
    raw = capabilities.get("api_versions") or capabilities.get("versions")
    majors: list[int] = []
    if isinstance(raw, Sequence) and not isinstance(raw, (str, bytes)):
        for item in raw:
            try:
                majors.append(int(item))
            except (TypeError, ValueError):
                continue
    elif capabilities.get("version") is not None:
        ver = str(capabilities.get("version"))
        head = ver.split(".", 1)[0]
        try:
            majors.append(int(head))
        except ValueError:
            pass
    return {
        "ok": True,
        "supported_majors": sorted(set(majors)),
        "server_version": capabilities.get("version"),
        "note": (
            "Parsed from caller-supplied capabilities — does not probe the "
            "network."
        ),
    }


def negotiate(
        *,
        client_major: int = DEFAULT_MAJOR,
        capabilities: Mapping | None = None,
) -> dict:
    """Choose an API major shared by client and server capabilities."""
    if int(client_major) not in SUPPORTED_MAJORS:
        return {
            "ok": False,
            "agreed_major": None,
            "reason": f"client major {client_major} not in SDK support set",
        }
    if capabilities is None:
        return {
            "ok": True,
            "agreed_major": int(client_major),
            "server_known": False,
            "headers": accept_headers(major=client_major),
            "note": (
                "No capabilities doc — client preference only; confirm with "
                "live /system/capabilities before production use."
            ),
        }
    parsed = parse_server_versions(capabilities)
    server = set(parsed.get("supported_majors") or [])
    if server and client_major not in server:
        return {
            "ok": False,
            "agreed_major": None,
            "server_known": True,
            "server_majors": sorted(server),
            "reason": (
                f"client major {client_major} not in server majors "
                f"{sorted(server)}"
            ),
        }
    return {
        "ok": True,
        "agreed_major": int(client_major),
        "server_known": bool(server),
        "server_majors": sorted(server),
        "headers": accept_headers(major=client_major),
        "note": "Negotiation over caller-supplied capabilities only",
    }
