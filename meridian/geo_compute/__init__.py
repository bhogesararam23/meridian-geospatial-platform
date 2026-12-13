"""Geographic compute partitioning helpers (no global-in-RAM assumption)."""

from .cross_region import (
    merge_region_hits,
    regions_for_bbox,
    regions_for_point,
)
from .incremental import fingerprint_region_inputs, plan_incremental
from .region_plan import (
    assign_points_to_regions,
    plan_xyz_regions,
    region_balance,
)
from .spatial_shard import (
    parent_region_id,
    plan_spatial_shards,
    summarize_shard_balance,
)
from .hierarchical_index import (
    child_region_ids,
    dirty_ancestors,
    plan_hierarchy,
)
from .artifact_replication import plan_artifact_replication
from .cross_region_aggregate import aggregate_region_results

__all__ = [
    "plan_xyz_regions",
    "assign_points_to_regions",
    "region_balance",
    "regions_for_bbox",
    "regions_for_point",
    "merge_region_hits",
    "plan_incremental",
    "fingerprint_region_inputs",
    "plan_spatial_shards",
    "parent_region_id",
    "summarize_shard_balance",
    "plan_hierarchy",
    "child_region_ids",
    "dirty_ancestors",
    "plan_artifact_replication",
    "aggregate_region_results",
]
