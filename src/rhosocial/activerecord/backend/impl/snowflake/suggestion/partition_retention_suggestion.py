# src/rhosocial/activerecord/backend/impl/snowflake/suggestion/partition_retention_suggestion.py
"""Snowflake's partition retention suggestion.

Snowflake has no declarative (RANGE/LIST/HASH) table partitioning: standard
tables are micro-partitioned automatically. There is therefore no mechanism to
retire old partitions by a cutoff; the refusal is explicit rather than silence.
"""

from __future__ import annotations

from ....suggestion import (
    PartitionProperty,
    PartitionRetentionRequest,
    PartitionRetentionSuggestion,
)
from ._common import _refused

__all__ = ["SnowflakePartitionRetentionSuggestionMixin"]


class SnowflakePartitionRetentionSuggestionMixin:
    """Answer Snowflake's lack of declarative partitioning explicitly."""

    def suggest_partition_retention(
        self, request: PartitionRetentionRequest
    ) -> PartitionRetentionSuggestion:
        return _refused(
            request,
            PartitionRetentionSuggestion,
            reasons={
                PartitionProperty.STRATEGY: (
                    "no RANGE/LIST/HASH strategy exposes partition boundaries"
                ),
                PartitionProperty.TABLE: (
                    "the engine micro-partitions every table; no partition DDL target exists"
                ),
                PartitionProperty.DEFINITIONS: (
                    "partition definitions are not user-addressable"
                ),
                PartitionProperty.CUTOFF: (
                    "no partition boundary is exposed, so a cutoff selects nothing"
                ),
            },
        )
