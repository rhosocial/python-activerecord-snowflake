# src/rhosocial/activerecord/backend/impl/snowflake/suggestion/partition_build_suggestion.py
"""Snowflake's partition build suggestion.

Snowflake has no declarative (RANGE/LIST/HASH) table partitioning: standard
tables are micro-partitioned automatically. Data layout is controlled through
``CLUSTER BY`` clustering keys, which is a separate feature, not partitioning.
There is therefore no mechanism to declare a partitioned table at CREATE time; the explicit "unsupported" state
(``False``) is returned — not silence — so a caller can report it as
unavailable rather than guessing. Unconditional, consults no probe.
"""

from ....suggestion import (
    PartitionBuildSuggestion,
    PartitionFallback,
    PartitionProperty,
    PartitionRequest,
    partition_property_reports,
)


class SnowflakePartitionBuildSuggestionMixin:
    """Answer Snowflake's lack of declarative partitioning explicitly."""

    def suggest_partition_build(self, request: PartitionRequest) -> PartitionBuildSuggestion:
        return PartitionBuildSuggestion(
            False,
            alternatives=(PartitionFallback.CLUSTER_BY,),
            reason=(
                "Snowflake has no declarative CREATE-time partitioning: standard "
                "tables are micro-partitioned by the engine, so there is no "
                "partition clause to build."
            ),
            property_reports=partition_property_reports(
                request.requested,
                (),
                {
                    PartitionProperty.STRATEGY: "no RANGE/LIST/HASH strategy can be declared",
                    PartitionProperty.TABLE: (
                        "the engine micro-partitions every table; no partition DDL target exists"
                    ),
                    PartitionProperty.KEYS: (
                        "keys become CLUSTER BY clustering keys, which are not partition keys"
                    ),
                    PartitionProperty.DEFINITIONS: "partition definitions cannot be declared at CREATE time",
                },
            ),
        )
