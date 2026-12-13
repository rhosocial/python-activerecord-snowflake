# src/rhosocial/activerecord/backend/impl/snowflake/suggestion/partition_remove_partitioning_suggestion.py
"""Snowflake's partition remove-partitioning suggestion.

Snowflake has no declarative (RANGE/LIST/HASH) table partitioning: standard
tables are micro-partitioned automatically. There is therefore no in-place
partitioning scheme to remove; dropping the table is the only operation that
does away with it.
"""

from __future__ import annotations

from ....suggestion import (
    PartitionOperation,
    PartitionProperty,
    PartitionRemovePartitioningRequest,
    PartitionRemovePartitioningSuggestion,
)
from ._common import _refused

__all__ = ["SnowflakePartitionRemovePartitioningSuggestionMixin"]


class SnowflakePartitionRemovePartitioningSuggestionMixin:
    """Answer Snowflake's lack of declarative partitioning explicitly."""

    def suggest_partition_remove_partitioning(
        self, request: PartitionRemovePartitioningRequest
    ) -> PartitionRemovePartitioningSuggestion:
        return _refused(
            request,
            PartitionRemovePartitioningSuggestion,
            alternatives=(PartitionOperation.TABLE_DROP,),
            reasons={
                PartitionProperty.TABLE: (
                    "the engine micro-partitions every table; no partition DDL target exists"
                ),
                PartitionProperty.STRATEGY: (
                    "no RANGE/LIST/HASH strategy exists to remove"
                ),
            },
        )
