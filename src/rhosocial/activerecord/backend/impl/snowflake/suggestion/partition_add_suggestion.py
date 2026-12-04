# src/rhosocial/activerecord/backend/impl/snowflake/suggestion/partition_add_suggestion.py
"""Snowflake's partition add suggestion.

Snowflake has no declarative (RANGE/LIST/HASH) table partitioning: standard
tables are micro-partitioned automatically. Data layout is controlled through
``CLUSTER BY`` clustering keys, which is a separate feature, not partitioning.
There is therefore no mechanism to add or attach a partition; the explicit "unsupported" state
(``False``) is returned — not silence — so a caller can report it as
unavailable rather than guessing. Unconditional, consults no probe.
"""

from typing import TYPE_CHECKING

from ....suggestion import PartitionAddSuggestion, partition_property_reports

if TYPE_CHECKING:  # pragma: no cover
    from ....expression.statements import PartitionByClause


class SnowflakePartitionAddSuggestionMixin:
    """Answer Snowflake's lack of declarative partitioning explicitly."""

    def suggest_partition_add(
        self, strategy: "PartitionByClause", plan: object
    ) -> PartitionAddSuggestion:
        return PartitionAddSuggestion(
            False,
            reason=(
                "Snowflake micro-partitions are engine-managed: no user-addressable "
                "partition object exists to add or attach."
            ),
            property_reports=partition_property_reports(
                ("strategy", "table", "partition", "definitions"),
                (),
                {
                    "strategy": "no RANGE/LIST/HASH strategy can be attached",
                    "table": "the engine micro-partitions every table; no partition DDL target exists",
                    "partition": "no single partition is addressable; micro-partitions have no user-facing id",
                    "definitions": "partition definitions cannot be added to an existing table",
                },
            ),
        )
