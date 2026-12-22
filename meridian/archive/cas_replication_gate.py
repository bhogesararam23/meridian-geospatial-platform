"""CAS replication gate for geographic artifact copies (offline).

Composes replication_plan without copying remote blobs or inventing
digests. Local verify stays opt-in via caller-supplied archive_root.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from .replication_plan import plan_replication


def gate_cas_replication(
        *,
        required_digests: Sequence[str],
        site_inventories: Mapping[str, Sequence[str]],
        primary_site: str | None = None,
) -> dict:
    """Plan CAS replication gaps without executing copies."""
    plan = plan_replication(
        required_digests=required_digests,
        site_inventories=site_inventories,
        primary_site=primary_site,
    )
    return {
        "ok": True,
        "plan": plan,
        "copied": False,
        "digests_invented": False,
        "executed": False,
        "verify_local": False,
        "note": (
            "CAS replication gate only — does not copy remote blobs or "
            "invent digests; pair with replication_verify.verify_local_presence "
            "when an archive_root is available."
        ),
    }
