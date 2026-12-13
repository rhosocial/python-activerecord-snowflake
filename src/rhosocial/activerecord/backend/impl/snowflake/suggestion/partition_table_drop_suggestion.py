# src/rhosocial/activerecord/backend/impl/snowflake/suggestion/partition_table_drop_suggestion.py
"""Snowflake's whole-partitioned-table drop suggestion.

Every Snowflake table is micro-partitioned by the engine, so there is no
table-level partition scheme to remove; dropping the table itself is ordinary
DDL. The answer is this backend's DROP TABLE suggestion adapted to the
partition operation value.
"""

from __future__ import annotations

from ....suggestion import (
    PartitionOperation,
    PartitionTableDropRequest,
    PartitionTableDropSuggestion,
    SuggestionAnswerStatus,
)

__all__ = ["SnowflakePartitionTableDropSuggestionMixin"]


class SnowflakePartitionTableDropSuggestionMixin:
    """Adapt this backend's DROP TABLE answer to the partition operation value."""

    def suggest_partition_table_drop(
        self, request: PartitionTableDropRequest
    ) -> PartitionTableDropSuggestion:
        answer = self.suggest_drop_table(request)
        refused = answer.status is SuggestionAnswerStatus.REFUSED
        return PartitionTableDropSuggestion(
            status=answer.status,
            state=answer.state,
            operations=answer.statements,
            alternatives=(PartitionOperation.TABLE_DROP,) if refused else (),
            property_reports=answer.property_reports,
        )
