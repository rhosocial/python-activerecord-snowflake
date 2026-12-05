# src/rhosocial/activerecord/backend/impl/snowflake/suggestion/partition_merge_suggestion.py
"""Snowflake's partition merge suggestion.

Snowflake has no declarative (RANGE/LIST/HASH) table partitioning: standard
tables are micro-partitioned automatically. Data layout is controlled through
``CLUSTER BY`` clustering keys, which is a separate feature, not partitioning.
There is therefore no mechanism to merge two adjacent partitions; the explicit "unsupported" state
(``False``) is returned — not silence — so a caller can report it as
unavailable rather than guessing. Unconditional, consults no probe.
"""

from ....suggestion import (
    PartitionMergeSuggestion,
    PartitionProperty,
    PartitionRequest,
    partition_property_reports,
)


class SnowflakePartitionMergeSuggestionMixin:
    """Answer Snowflake's lack of declarative partitioning explicitly."""

    def suggest_partition_merge(self, request: PartitionRequest) -> PartitionMergeSuggestion:
        return PartitionMergeSuggestion(
            False,
            reason=(
                "Snowflake micro-partitions are engine-managed and not "
                "user-addressable, so no two adjacent partitions can be merged."
            ),
            property_reports=partition_property_reports(
                request.requested,
                (),
                {
                    PartitionProperty.STRATEGY: "no RANGE/LIST/HASH strategy exposes mergeable partitions",
                    PartitionProperty.TABLE: (
                        "the engine micro-partitions every table; no partition DDL target exists"
                    ),
                    PartitionProperty.PARTITIONS: (
                        "adjacent partitions are not addressable, so there is no pair to merge"
                    ),
                },
            ),
        )
