# src/rhosocial/activerecord/backend/impl/snowflake/suggestion/partition_retention_suggestion.py
"""Snowflake's partition retention suggestion.

Snowflake has no declarative (RANGE/LIST/HASH) table partitioning: standard
tables are micro-partitioned automatically. Data layout is controlled through
``CLUSTER BY`` clustering keys, which is a separate feature, not partitioning.
There is therefore no mechanism to retire old partitions by a cutoff; the explicit "unsupported" state
(``False``) is returned — not silence — so a caller can report it as
unavailable rather than guessing. Unconditional, consults no probe.
"""

from typing import TYPE_CHECKING

from ....suggestion import PartitionRetentionSuggestion, partition_property_reports

if TYPE_CHECKING:  # pragma: no cover
    from ....expression.statements import PartitionByClause


class SnowflakePartitionRetentionSuggestionMixin:
    """Answer Snowflake's lack of declarative partitioning explicitly."""

    def suggest_partition_retention(
        self, strategy: "PartitionByClause", plan: object
    ) -> PartitionRetentionSuggestion:
        return PartitionRetentionSuggestion(
            False,
            reason=(
                "Snowflake micro-partitions are engine-managed and have no "
                "user-visible boundaries, so a cutoff selects nothing to retire."
            ),
            property_reports=partition_property_reports(
                ("strategy", "table", "definitions", "cutoff"),
                (),
                {
                    "strategy": "no RANGE/LIST/HASH strategy exposes partition boundaries",
                    "table": "the engine micro-partitions every table; no partition DDL target exists",
                    "definitions": "partition definitions are not user-addressable",
                    "cutoff": "no partition boundary is exposed, so a cutoff selects nothing",
                },
            ),
        )
