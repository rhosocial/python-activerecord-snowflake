# src/rhosocial/activerecord/backend/impl/snowflake/suggestion/alter_table_level_suggestion.py
"""Snowflake's table-level ALTER suggestions: partition, options, rename.

A table rename is native when the dialect advertises ``RENAME TO``.  The other
two have no standard-table spelling:

* partitioning is AUTOMATIC (micro-partitions); ``CLUSTER BY`` is clustering,
  a different clause for a similar intent, not partition DDL;
* table options are set at CREATE TABLE time, and the portable ALTER TABLE
  vocabulary has no branch for them.
"""

from __future__ import annotations

from ....expression.objects import Table
from ....expression.statements import AlterTableStatement, RenameTableAction
from ....suggestion import (
    AlterPartitionRequest,
    AlterPartitionSuggestion,
    AlterRenameTableRequest,
    AlterRenameTableSuggestion,
    AlterStep,
    AlterStepRole,
    AlterTableOptionsRequest,
    AlterTableOptionsSuggestion,
    ChangePointFallback,
)
from ._alter_common import _refused, _valued

__all__ = ["SnowflakeAlterTableLevelSuggestionMixin"]


class SnowflakeAlterTableLevelSuggestionMixin:
    """Answer partition, table-options and rename-table operations."""

    def suggest_alter_partition(self, request: AlterPartitionRequest) -> AlterPartitionSuggestion:
        table = request.table
        if not isinstance(table, Table):
            return _refused(
                request,
                AlterPartitionSuggestion,
                reason="ALTER TABLE needs an expression Table reference",
                fallbacks=(ChangePointFallback.SUPPLY_DECLARATION,),
            )
        return _refused(
            request,
            AlterPartitionSuggestion,
            reason=(
                "Snowflake standard tables have no declarative partitioning; "
                "micro-partitions are automatic, and use CLUSTER BY to co-locate "
                "rows by these columns"
            ),
            fallbacks=(ChangePointFallback.OTHER_CLAUSE,),
        )

    def suggest_alter_table_options(
        self, request: AlterTableOptionsRequest
    ) -> AlterTableOptionsSuggestion:
        table = request.table
        if not isinstance(table, Table):
            return _refused(
                request,
                AlterTableOptionsSuggestion,
                reason="ALTER TABLE needs an expression Table reference",
                fallbacks=(ChangePointFallback.SUPPLY_DECLARATION,),
            )
        return _refused(
            request,
            AlterTableOptionsSuggestion,
            reason=(
                "Snowflake sets table options at CREATE TABLE time; ALTER TABLE has "
                "no branch for them"
            ),
            fallbacks=(ChangePointFallback.MIGRATION,),
        )

    def suggest_alter_rename_table(
        self, request: AlterRenameTableRequest
    ) -> AlterRenameTableSuggestion:
        table = request.table
        if not isinstance(table, Table):
            return _refused(
                request,
                AlterRenameTableSuggestion,
                reason="ALTER TABLE needs an expression Table reference",
                fallbacks=(ChangePointFallback.SUPPLY_DECLARATION,),
            )
        if not self.supports_rename_table():
            return _refused(
                request,
                AlterRenameTableSuggestion,
                reason="Snowflake does not support ALTER TABLE RENAME TO",
                fallbacks=(ChangePointFallback.OTHER_CLAUSE,),
            )
        step = AlterStep(
            AlterStepRole.RENAME_TABLE,
            AlterTableStatement(self, table, RenameTableAction(self, table.name, request.new_name)),
            target=request.new_name,
        )
        return _valued(self, request, AlterRenameTableSuggestion, (step,))
