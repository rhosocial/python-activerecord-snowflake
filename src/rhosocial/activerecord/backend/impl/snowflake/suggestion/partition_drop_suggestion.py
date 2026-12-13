# src/rhosocial/activerecord/backend/impl/snowflake/suggestion/partition_drop_suggestion.py
"""Snowflake's partition drop suggestion.

Snowflake has no declarative (RANGE/LIST/HASH) table partitioning: standard
tables are micro-partitioned automatically. There is therefore no mechanism to
drop or detach a partition; the refusal is explicit rather than silence.
"""

from __future__ import annotations

from ....suggestion import (
    PartitionDropRequest,
    PartitionDropSuggestion,
    PartitionProperty,
)
from ._common import _refused

__all__ = ["SnowflakePartitionDropSuggestionMixin"]


class SnowflakePartitionDropSuggestionMixin:
    """Answer Snowflake's lack of declarative partitioning explicitly."""

    def suggest_partition_drop(self, request: PartitionDropRequest) -> PartitionDropSuggestion:
        return _refused(
            request,
            PartitionDropSuggestion,
            reasons={
                PartitionProperty.STRATEGY: "no RANGE/LIST/HASH strategy can be dropped",
                PartitionProperty.TABLE: (
                    "the engine micro-partitions every table; no partition DDL target exists"
                ),
                PartitionProperty.NAMES: (
                    "partition names do not exist, so no name can be dropped"
                ),
            },
        )
