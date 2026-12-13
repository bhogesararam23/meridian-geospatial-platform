"""Client authentication helpers for the Python SDK.

Documents supported modes without minting API keys. Pair with
``meridian.developer.auth_plan`` for platform-side checklists.
"""
from __future__ import annotations

from typing import Mapping


def bearer_header(api_key: str) -> dict[str, str]:
    """Build an Authorization header dict; does not validate key material."""
    key = str(api_key or "").strip()
    if not key:
        raise ValueError("api_key required")
    return {"Authorization": f"Bearer {key}"}


def auth_mode_inventory() -> dict:
    return {
        "ok": True,
        "preferred": "api_key_header",
        "modes": (
            {"id": "api_key_header", "header": "Authorization", "scheme": "Bearer"},
            {"id": "local_fixture", "note": "offline fixtures — no credentials"},
        ),
        "credentials_invented": False,
        "note": (
            "SDK auth inventory only — keys must be provisioned out-of-band."
        ),
    }


def apply_auth_headers(
        headers: Mapping[str, str] | None,
        *,
        api_key: str | None = None,
) -> dict[str, str]:
    """Merge Bearer auth into a header map when ``api_key`` is provided."""
    out = dict(headers or {})
    if api_key is not None and str(api_key).strip():
        out.update(bearer_header(api_key))
    return out
