# src/rhosocial/activerecord/backend/impl/snowflake/suggestion/partition_split_suggestion.py
"""Snowflake's partition split suggestion.

Snowflake has no declarative (RANGE/LIST/HASH) table partitioning: standard
tables are micro-partitioned automatically. Data layout is controlled through
``CLUSTER BY`` clustering keys, which is a separate feature, not partitioning.
There is therefore no mechanism to split one partition into two; the explicit "unsupported" state
(``False``) is returned — not silence — so a caller can report it as
unavailable rather than guessing. Unconditional, consults no probe.
"""

from typing import TYPE_CHECKING

from ....suggestion import PartitionSplitSuggestion, partition_property_reports

if TYPE_CHECKING:  # pragma: no cover
    from ....expression.statements import PartitionByClause


class SnowflakePartitionSplitSuggestionMixin:
    """Answer Snowflake's lack of declarative partitioning explicitly."""

    def suggest_partition_split(
        self, strategy: "PartitionByClause", plan: object
    ) -> PartitionSplitSuggestion:
        return PartitionSplitSuggestion(
            False,
            reason=(
                "Snowflake micro-partitions are engine-managed and not "
                "user-addressable, so no partition can be split into two."
            ),
            property_reports=partition_property_reports(
                ("strategy", "table", "partition", "definitions"),
                (),
                {
                    "strategy": "no RANGE/LIST/HASH strategy exposes splittable partitions",
                    "table": "the engine micro-partitions every table; no partition DDL target exists",
                    "partition": "no single partition is addressable, so there is nothing to split",
                    "definitions": "replacement partition definitions cannot be declared",
                },
            ),
        )
