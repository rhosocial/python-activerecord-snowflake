# src/rhosocial/activerecord/backend/impl/snowflake/suggestion/partition_add_suggestion.py
"""Snowflake's partition add suggestion.

Snowflake has no declarative (RANGE/LIST/HASH) table partitioning: standard
tables are micro-partitioned automatically. There is therefore no mechanism to
add or attach a partition; the refusal is explicit rather than silence.
"""

from __future__ import annotations

from ....suggestion import (
    PartitionAddRequest,
    PartitionAddSuggestion,
    PartitionProperty,
)
from ._common import _refused

__all__ = ["SnowflakePartitionAddSuggestionMixin"]


class SnowflakePartitionAddSuggestionMixin:
    """Answer Snowflake's lack of declarative partitioning explicitly."""

    def suggest_partition_add(self, request: PartitionAddRequest) -> PartitionAddSuggestion:
        return _refused(
            request,
            PartitionAddSuggestion,
            reasons={
                PartitionProperty.STRATEGY: "no RANGE/LIST/HASH strategy can be attached",
                PartitionProperty.TABLE: (
                    "the engine micro-partitions every table; no partition DDL target exists"
                ),
                PartitionProperty.DEFINITIONS: (
                    "partition definitions cannot be added to an existing table"
                ),
                PartitionProperty.SOURCE: (
                    "no partition is addressable as a source"
                ),
                PartitionProperty.SUBPARTITION: (
                    "Snowflake has no subpartitioning"
                ),
            },
        )
