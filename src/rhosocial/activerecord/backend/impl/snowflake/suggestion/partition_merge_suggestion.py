# src/rhosocial/activerecord/backend/impl/snowflake/suggestion/partition_merge_suggestion.py
"""Snowflake's partition merge suggestion.

Snowflake has no declarative (RANGE/LIST/HASH) table partitioning: standard
tables are micro-partitioned automatically. There is therefore no mechanism to
merge two adjacent partitions; the refusal is explicit rather than silence.
"""

from __future__ import annotations

from ....suggestion import (
    PartitionMergeRequest,
    PartitionMergeSuggestion,
    PartitionProperty,
)
from ._common import _refused

__all__ = ["SnowflakePartitionMergeSuggestionMixin"]


class SnowflakePartitionMergeSuggestionMixin:
    """Answer Snowflake's lack of declarative partitioning explicitly."""

    def suggest_partition_merge(self, request: PartitionMergeRequest) -> PartitionMergeSuggestion:
        return _refused(
            request,
            PartitionMergeSuggestion,
            reasons={
                PartitionProperty.STRATEGY: (
                    "no RANGE/LIST/HASH strategy exposes mergeable partitions"
                ),
                PartitionProperty.TABLE: (
                    "the engine micro-partitions every table; no partition DDL target exists"
                ),
                PartitionProperty.SOURCE: (
                    "adjacent partitions are not addressable, so there is no source to merge"
                ),
                PartitionProperty.TARGET: (
                    "adjacent partitions are not addressable, so there is no merged target"
                ),
            },
        )
