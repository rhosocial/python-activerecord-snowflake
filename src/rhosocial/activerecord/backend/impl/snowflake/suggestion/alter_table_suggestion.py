# src/rhosocial/activerecord/backend/impl/snowflake/suggestion/alter_table_suggestion.py
"""Snowflake's ALTER TABLE plan.

Snowflake can add, drop and rename a column, add/drop a constraint, comment on
a table or column, create/drop a sequence and rename the table.  It has no
secondary indexes and no declarative table partitioning; those changes are
refused with the routes the engine leaves instead.  DDL commits each statement
on its own, so a multi-step chain is ``STOP_AND_REPORT``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ....expression.objects import Sequence, Table
from ....expression.statements import CommentObjectType, CommentOnStatement
from ....suggestion import (
    AlterStep,
    AlterStepRole,
    AlterTableSuggestion,
    ChangePointFallback,
    CommentTarget,
    SuggestionAnswerStatus,
    SuggestionValueState,
    TableObjectOperation,
    chain_advisories,
    dialect_transactional_ddl,
    failure_policy,
    suggestion_property_reports,
)

if TYPE_CHECKING:  # pragma: no cover
    from ....suggestion import AlterTableRequest

__all__ = ["SnowflakeAlterTableSuggestionMixin"]


class SnowflakeAlterTableSuggestionMixin:
    """Answer Snowflake's in-place ALTER chain, or the route it needs instead."""

    def suggest_alter_table(self, request: "AlterTableRequest") -> AlterTableSuggestion:
        if not isinstance(request.table, Table):
            return AlterTableSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                alternatives=(ChangePointFallback.SUPPLY_DECLARATION,),
                reason="ALTER TABLE needs an expression Table reference",
            )
        if request.indexes:
            return AlterTableSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                alternatives=(ChangePointFallback.MIGRATION,),
                reason="Snowflake has no secondary indexes",
            )
        if request.table_options is not None:
            return AlterTableSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                alternatives=(ChangePointFallback.OTHER_CLAUSE,),
                reason="Snowflake table options have no portable ALTER expression",
            )
        if request.partition is not None:
            return AlterTableSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                alternatives=(ChangePointFallback.MIGRATION,),
                reason="Snowflake standard tables have no declarative partitioning",
            )

        from ....expression.statements import (
            AddColumnAction,
            AddTableConstraintAction,
            AlterTableStatement,
            CreateSequenceStatement,
            DropColumnAction,
            DropSequenceStatement,
            DropTableConstraintAction,
            RenameColumnAction,
            RenameTableAction,
        )

        table = request.table
        sequence_create = []
        drops = []
        changes = []
        additions = []
        comments = []
        sequence_drop = []
        rename = []

        for sequence in request.sequences:
            target = sequence.new_name or sequence.name
            if sequence.operation is TableObjectOperation.DROP:
                sequence_drop.append(
                    AlterStep(
                        AlterStepRole.SEQUENCE_DROP,
                        DropSequenceStatement(self, Sequence(self, sequence.name)),
                        target=sequence.name,
                    )
                )
            elif sequence.operation is TableObjectOperation.CREATE:
                statement = None
                if sequence.name:
                    statement = CreateSequenceStatement(self, Sequence(self, sequence.name))
                sequence_create.append(
                    AlterStep(AlterStepRole.SEQUENCE_CREATE, statement, target=target)
                )
            else:
                sequence_drop.append(
                    AlterStep(
                        AlterStepRole.SEQUENCE_DROP,
                        DropSequenceStatement(self, Sequence(self, sequence.name)),
                        target=sequence.name,
                    )
                )
                statement = None
                if target:
                    statement = CreateSequenceStatement(self, Sequence(self, target))
                sequence_create.append(
                    AlterStep(AlterStepRole.SEQUENCE_CREATE, statement, target=target)
                )

        for column in request.columns:
            if column.operation is TableObjectOperation.DROP:
                drops.append(
                    AlterStep(
                        AlterStepRole.DROP_COLUMN,
                        AlterTableStatement(self, table, DropColumnAction(self, column.name)),
                        target=column.name,
                    )
                )
            elif column.operation is TableObjectOperation.RENAME:
                statement = None
                if self.supports_rename_column():
                    statement = AlterTableStatement(
                        self,
                        table,
                        RenameColumnAction(
                            self,
                            old_name=column.name,
                            new_name=column.new_name,
                        ),
                    )
                changes.append(
                    AlterStep(AlterStepRole.RENAME_COLUMN, statement, target=column.new_name)
                )
            elif column.operation is TableObjectOperation.CREATE:
                statement = None
                if column.new_declaration is not None:
                    statement = AlterTableStatement(
                        self,
                        table,
                        AddColumnAction(self, column.new_declaration),
                    )
                additions.append(AlterStep(AlterStepRole.ADD_COLUMN, statement, target=column.name))
            elif column.operation is TableObjectOperation.REORDER:
                changes.append(AlterStep(AlterStepRole.REORDER_COLUMN, target=column.name))
            else:
                changes.append(AlterStep(AlterStepRole.MODIFY_COLUMN, target=column.name))

        for constraint in request.constraints:
            target = constraint.name or str(constraint.kind)
            if constraint.operation is TableObjectOperation.DROP:
                drops.append(
                    AlterStep(
                        AlterStepRole.DROP_CONSTRAINT,
                        AlterTableStatement(
                            self,
                            table,
                            DropTableConstraintAction(
                                self,
                                constraint_name=constraint.name,
                                constraint=constraint.old_declaration,
                            ),
                        ),
                        target=target,
                    )
                )
                continue
            if constraint.operation in (
                TableObjectOperation.ALTER,
                TableObjectOperation.RENAME,
            ):
                drops.append(
                    AlterStep(
                        AlterStepRole.DROP_CONSTRAINT,
                        AlterTableStatement(
                            self,
                            table,
                            DropTableConstraintAction(
                                self,
                                constraint_name=constraint.name,
                                constraint=constraint.old_declaration,
                            ),
                        ),
                        target=target,
                    )
                )
            statement = None
            if constraint.declaration is not None:
                statement = AlterTableStatement(
                    self, table, AddTableConstraintAction(self, constraint.declaration)
                )
            additions.append(
                AlterStep(
                    AlterStepRole.ADD_CONSTRAINT,
                    statement,
                    target=constraint.new_name or target,
                )
            )

        comments.extend(self._comment_steps(request.comments, table))
        if request.rename:
            rename.append(
                AlterStep(
                    AlterStepRole.RENAME_TABLE,
                    AlterTableStatement(
                        self,
                        table,
                        RenameTableAction(self, table.name, request.rename),
                    ),
                    target=request.rename,
                )
            )

        steps = tuple(
            sequence_create + drops + changes + additions + comments + sequence_drop + rename
        )
        requires_data = any(
            column.needs_backfill or column.data_change for column in request.columns
        )
        transactional = dialect_transactional_ddl(self)
        honoured = tuple(item.value for item in request.requested)
        return AlterTableSuggestion(
            status=SuggestionAnswerStatus.SATISFIED,
            state=SuggestionValueState.ABSORBED,
            steps=steps,
            ordered=True,
            failure_policy=failure_policy(transactional, len(steps) or 1),
            advisories=chain_advisories(transactional, len(steps) or 1),
            property_reports=suggestion_property_reports(honoured, honoured),
            requires_data=requires_data,
        )

    def _comment_steps(self, comments, table) -> list:
        steps = []
        for comment in comments or ():
            target = comment.column or "table"
            column = comment.column if comment.target is CommentTarget.COLUMN else None
            text = None if comment.clear else comment.new_text
            statement = CommentOnStatement(
                self,
                CommentObjectType.COLUMN if column else CommentObjectType.TABLE,
                table,
                text,
                column=column,
            )
            steps.append(AlterStep(AlterStepRole.COMMENT, statement, target=target))
        return steps
