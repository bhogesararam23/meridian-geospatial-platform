"""Deprecated compatibility shim for the M8 gateway HTTP client.

.. deprecated::
    Use ``from meridian_client import MeridianClient`` from ``sdks/python``.
    This module re-exports that SDK client (path-segment encoding, retries,
    redirect refusal). The previous unencoded ``httpx`` client is gone.
"""
from __future__ import annotations

import sys
import warnings
from pathlib import Path

warnings.warn(
    "meridian.gateway.client is deprecated; use "
    "`from meridian_client import MeridianClient` (see sdks/python) instead.",
    DeprecationWarning,
    stacklevel=2,
)

_sdk_root = Path(__file__).resolve().parents[2] / "sdks" / "python"
if _sdk_root.is_dir() and str(_sdk_root) not in sys.path:
    sys.path.insert(0, str(_sdk_root))

try:
    from meridian_client import (  # noqa: E402
        MeridianChecksumError,
        MeridianClient,
        MeridianError,
        MeridianTimeoutError,
    )
except ImportError as exc:  # pragma: no cover - mis-packaged checkout
    raise ImportError(
        "meridian.gateway.client is deprecated. Install or add "
        "sdks/python to PYTHONPATH, then "
        "`from meridian_client import MeridianClient`."
    ) from exc

__all__ = [
    "MeridianChecksumError",
    "MeridianClient",
    "MeridianError",
    "MeridianTimeoutError",
]
