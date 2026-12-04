# src/rhosocial/activerecord/backend/impl/snowflake/suggestion/partition_drop_suggestion.py
"""Snowflake's partition drop suggestion.

Snowflake has no declarative (RANGE/LIST/HASH) table partitioning: standard
tables are micro-partitioned automatically. Data layout is controlled through
``CLUSTER BY`` clustering keys, which is a separate feature, not partitioning.
There is therefore no mechanism to drop or detach a partition; the explicit "unsupported" state
(``False``) is returned — not silence — so a caller can report it as
unavailable rather than guessing. Unconditional, consults no probe.
"""

from typing import TYPE_CHECKING

from ....suggestion import PartitionDropSuggestion, partition_property_reports

if TYPE_CHECKING:  # pragma: no cover
    from ....expression.statements import PartitionByClause


class SnowflakePartitionDropSuggestionMixin:
    """Answer Snowflake's lack of declarative partitioning explicitly."""

    def suggest_partition_drop(
        self, strategy: "PartitionByClause", plan: object
    ) -> PartitionDropSuggestion:
        return PartitionDropSuggestion(
            False,
            reason=(
                "Snowflake micro-partitions are engine-managed: no user-addressable "
                "partition exists to drop or detach."
            ),
            property_reports=partition_property_reports(
                ("strategy", "table", "names"),
                (),
                {
                    "strategy": "no RANGE/LIST/HASH strategy can be dropped",
                    "table": "the engine micro-partitions every table; no partition DDL target exists",
                    "names": "partition names do not exist, so no name can be dropped",
                },
            ),
        )
