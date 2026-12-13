# src/rhosocial/activerecord/backend/impl/snowflake/suggestion/partition_split_suggestion.py
"""Snowflake's partition split suggestion.

Snowflake has no declarative (RANGE/LIST/HASH) table partitioning: standard
tables are micro-partitioned automatically. There is therefore no mechanism to
split one partition into two; the refusal is explicit rather than silence.
"""

from __future__ import annotations

from ....suggestion import (
    PartitionProperty,
    PartitionSplitRequest,
    PartitionSplitSuggestion,
)
from ._common import _refused

__all__ = ["SnowflakePartitionSplitSuggestionMixin"]


class SnowflakePartitionSplitSuggestionMixin:
    """Answer Snowflake's lack of declarative partitioning explicitly."""

    def suggest_partition_split(self, request: PartitionSplitRequest) -> PartitionSplitSuggestion:
        return _refused(
            request,
            PartitionSplitSuggestion,
            reasons={
                PartitionProperty.STRATEGY: (
                    "no RANGE/LIST/HASH strategy exposes splittable partitions"
                ),
                PartitionProperty.TABLE: (
                    "the engine micro-partitions every table; no partition DDL target exists"
                ),
                PartitionProperty.SOURCE: (
                    "no single partition is addressable, so there is no source to split"
                ),
                PartitionProperty.TARGET: (
                    "replacement partition definitions cannot be declared"
                ),
            },
        )
