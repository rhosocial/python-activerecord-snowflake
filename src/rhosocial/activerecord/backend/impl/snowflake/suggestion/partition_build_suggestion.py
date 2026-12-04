# src/rhosocial/activerecord/backend/impl/snowflake/suggestion/partition_build_suggestion.py
"""Snowflake's partition build suggestion.

Snowflake has no declarative (RANGE/LIST/HASH) table partitioning: standard
tables are micro-partitioned automatically. Data layout is controlled through
``CLUSTER BY`` clustering keys, which is a separate feature, not partitioning.
There is therefore no mechanism to declare a partitioned table at CREATE time; the explicit "unsupported" state
(``False``) is returned — not silence — so a caller can report it as
unavailable rather than guessing. Unconditional, consults no probe.
"""

from typing import TYPE_CHECKING

from ....suggestion import PartitionBuildSuggestion, partition_property_reports

if TYPE_CHECKING:  # pragma: no cover
    from ....expression.statements import PartitionByClause


class SnowflakePartitionBuildSuggestionMixin:
    """Answer Snowflake's lack of declarative partitioning explicitly."""

    def suggest_partition_build(
        self, strategy: "PartitionByClause", plan: object
    ) -> PartitionBuildSuggestion:
        return PartitionBuildSuggestion(
            False,
            alternatives=("CLUSTER BY",),
            reason=(
                "Snowflake has no declarative CREATE-time partitioning: standard "
                "tables are micro-partitioned by the engine, so there is no "
                "partition clause to build."
            ),
            property_reports=partition_property_reports(
                ("strategy", "table", "keys", "definitions"),
                (),
                {
                    "strategy": "no RANGE/LIST/HASH strategy can be declared",
                    "table": "the engine micro-partitions every table; no partition DDL target exists",
                    "keys": "keys become CLUSTER BY clustering keys, which are not partition keys",
                    "definitions": "partition definitions cannot be declared at CREATE time",
                },
            ),
        )
