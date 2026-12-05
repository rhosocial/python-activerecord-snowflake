# src/rhosocial/activerecord/backend/impl/snowflake/suggestion/partition_table_alter_suggestion.py
"""Snowflake's partition table_alter suggestion.

Snowflake has no declarative (RANGE/LIST/HASH) table partitioning: standard
tables are micro-partitioned automatically. Data layout is controlled through
``CLUSTER BY`` clustering keys, which is a separate feature, not partitioning.
There is therefore no mechanism to alter the table's partitioning scheme; the explicit "unsupported" state
(``False``) is returned — not silence — so a caller can report it as
unavailable rather than guessing. Unconditional, consults no probe.
"""

from ....suggestion import (
    PartitionFallback,
    PartitionProperty,
    PartitionRequest,
    PartitionTableAlterSuggestion,
    partition_property_reports,
)


class SnowflakePartitionTableAlterSuggestionMixin:
    """Answer Snowflake's lack of declarative partitioning explicitly."""

    def suggest_partition_table_alter(
        self, request: PartitionRequest
    ) -> PartitionTableAlterSuggestion:
        return PartitionTableAlterSuggestion(
            False,
            alternatives=(PartitionFallback.CLUSTER_BY,),
            reason=(
                "Snowflake micro-partitions are engine-managed, so there is no "
                "partition DDL to alter; CLUSTER BY changes clustering, not "
                "partitioning."
            ),
            property_reports=partition_property_reports(
                request.requested,
                (),
                {
                    PartitionProperty.STRATEGY: "no RANGE/LIST/HASH strategy exists to alter",
                    PartitionProperty.TABLE: (
                        "the engine micro-partitions every table; no partition DDL target exists"
                    ),
                    PartitionProperty.MODE: "no partition scheme exists for the plan's mode to alter",
                },
            ),
        )
