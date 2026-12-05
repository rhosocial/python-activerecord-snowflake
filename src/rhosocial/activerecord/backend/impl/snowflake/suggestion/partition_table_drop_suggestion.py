# src/rhosocial/activerecord/backend/impl/snowflake/suggestion/partition_table_drop_suggestion.py
"""Snowflake's partition table_drop suggestion.

Snowflake has no declarative (RANGE/LIST/HASH) table partitioning: standard
tables are micro-partitioned automatically. Data layout is controlled through
``CLUSTER BY`` clustering keys, which is a separate feature, not partitioning.
There is therefore no mechanism to drop the whole partitioned table; the explicit "unsupported" state
(``False``) is returned — not silence — so a caller can report it as
unavailable rather than guessing. Unconditional, consults no probe.
"""

from ....suggestion import (
    PartitionFallback,
    PartitionProperty,
    PartitionRequest,
    PartitionTableDropSuggestion,
    partition_property_reports,
)


class SnowflakePartitionTableDropSuggestionMixin:
    """Answer Snowflake's lack of declarative partitioning explicitly."""

    def suggest_partition_table_drop(
        self, request: PartitionRequest
    ) -> PartitionTableDropSuggestion:
        return PartitionTableDropSuggestion(
            False,
            alternatives=(PartitionFallback.TABLE_DROP,),
            reason=(
                "Snowflake tables are micro-partitioned by the engine and have no "
                "table-level partition scheme whose removal this suggestion could "
                "describe; the table itself can be dropped with ordinary DDL."
            ),
            property_reports=partition_property_reports(
                request.requested,
                (),
                {
                    PartitionProperty.STRATEGY: "no RANGE/LIST/HASH scheme exists to drop",
                    PartitionProperty.TABLE: (
                        "the engine micro-partitions every table; no partition DDL target exists"
                    ),
                },
            ),
        )
