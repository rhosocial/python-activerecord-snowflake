# src/rhosocial/activerecord/backend/impl/snowflake/suggestion/partition_build_suggestion.py
"""Snowflake's partition creation suggestion.

Snowflake has no declarative (RANGE/LIST/HASH) table partitioning: standard
tables are micro-partitioned automatically. Data layout is controlled through
``CLUSTER BY`` clustering keys, which is a separate feature, not partitioning.
There is therefore no mechanism to declare a partitioned table at CREATE time;
the refusal is explicit rather than silence, so a caller can report it as
unavailable rather than guessing.
"""

from __future__ import annotations

from ....suggestion import (
    PartitionBuildRequest,
    PartitionBuildSuggestion,
    PartitionProperty,
)
from ._common import _refused

__all__ = ["SnowflakePartitionBuildSuggestionMixin"]


class SnowflakePartitionBuildSuggestionMixin:
    """Answer Snowflake's lack of declarative partitioning explicitly."""

    def suggest_partition_build(self, request: PartitionBuildRequest) -> PartitionBuildSuggestion:
        return _refused(
            request,
            PartitionBuildSuggestion,
            reasons={
                PartitionProperty.STRATEGY: "no RANGE/LIST/HASH strategy can be declared",
                PartitionProperty.TABLE: (
                    "the engine micro-partitions every table; no partition DDL target exists"
                ),
                PartitionProperty.KEYS: (
                    "keys become CLUSTER BY clustering keys, which are not partition keys"
                ),
                PartitionProperty.DEFINITIONS: (
                    "partition definitions cannot be declared at CREATE time"
                ),
            },
        )
