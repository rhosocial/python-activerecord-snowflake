# src/rhosocial/activerecord/backend/impl/snowflake/suggestion/alter_table_suggestion.py
"""Snowflake's ALTER TABLE plan: one executable chain, or an explicit refusal.

Snowflake spells an in-place column change with ``ADD COLUMN``, ``DROP COLUMN``,
``RENAME COLUMN`` and ``MODIFY COLUMN``; the last one re-specifies the whole
column, so a type change, a nullability change and a default change all ride
the same action.  It can also add/drop table constraints, rename the table,
comment on the table or a column, and create/drop sequences.

The object kinds that have no standard-table spelling are refused as a whole
with the route the engine leaves instead:

* ``ALTER TABLE`` has no column-position clause, so a reorder needs a
  rebuilt table;
* standard tables have no secondary indexes (the index DDL is hybrid-table
  only), so an index change is a migration;
* no declarative partitioning exists (micro-partitions are automatic and
  ``CLUSTER BY`` is clustering, not partition DDL), and table options have no
  portable ``ALTER TABLE`` expression.

A satisfying answer is ``SATISFIED / VALUED`` and carries every step's expression
in ``statements``.  No step is left without a payload: if one cannot be built
the answer is ``REFUSED / ABSENT`` with a reason and an alternative, never an
``ABSORBED`` placeholder for a later party to finish.

Every statement is built from existing expression nodes and through the dialect
methods that own the spelling (``alter_column_type_action`` for the
``MODIFY COLUMN`` re-specification); the suggestion module renders no SQL of
its own.  DDL commits each statement on its own, so a multi-step chain is
``STOP_AND_REPORT``.

Evidence: https://docs.snowflake.com/en/sql-reference/sql/alter-table and
https://docs.snowflake.com/en/sql-reference/sql/alter-table-column.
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
                property_reports=suggestion_property_reports(
                    tuple(item.value for item in request.requested),
                    (),
                    {
                        item.value: "ALTER TABLE needs an expression Table reference"
                        for item in request.requested
                    },
                ),
            )
        if request.indexes:
            reason = (
                "Snowflake standard tables have no secondary indexes; index DDL is "
                "hybrid-table only"
            )
            return AlterTableSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                alternatives=(ChangePointFallback.MIGRATION,),
                reason=reason,
                property_reports=suggestion_property_reports(
                    tuple(item.value for item in request.requested),
                    (),
                    {item.value: reason for item in request.requested},
                ),
            )
        if request.table_options is not None:
            reason = (
                "Snowflake sets table options at CREATE TABLE time; ALTER TABLE has "
                "no branch for them"
            )
            return AlterTableSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                alternatives=(ChangePointFallback.MIGRATION,),
                reason=reason,
                property_reports=suggestion_property_reports(
                    tuple(item.value for item in request.requested),
                    (),
                    {item.value: reason for item in request.requested},
                ),
            )
        if request.partition is not None:
            reason = (
                "Snowflake standard tables have no declarative partitioning; "
                "micro-partitions are automatic, and use CLUSTER BY to co-locate "
                "rows by these columns"
            )
            return AlterTableSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                alternatives=(ChangePointFallback.OTHER_CLAUSE,),
                reason=reason,
                property_reports=suggestion_property_reports(
                    tuple(item.value for item in request.requested),
                    (),
                    {item.value: reason for item in request.requested},
                ),
            )

        from ....expression.statements import (
            AddColumnAction,
            AddTableConstraintAction,
            AlterTableStatement,
            ColumnDefaultConstraint,
            ColumnDefinition,
            ColumnNotNullConstraint,
            ColumnNullableConstraint,
            ConstraintValidation,
            CreateSequenceStatement,
            DropColumnAction,
            DropSequenceStatement,
            DropTableConstraintAction,
            RenameColumnAction,
            RenameTableAction,
            TableCheckConstraint,
            TableConstraint,
            TableForeignKeyConstraint,
            TablePrimaryKeyConstraint,
            TableUniqueConstraint,
        )

        table = request.table
        sequence_create = []
        constraint_drops = []
        column_drops = []
        column_renames = []
        column_modifies = []
        column_adds = []
        constraint_adds = []
        comment_steps = []
        sequence_drop = []
        table_rename = []

        for sequence in request.sequences:
            if sequence.operation is TableObjectOperation.DROP:
                sequence_drop.append(
                    AlterStep(
                        AlterStepRole.SEQUENCE_DROP,
                        DropSequenceStatement(self, Sequence(self, sequence.name)),
                        target=sequence.name,
                    )
                )
                continue
            if sequence.operation is not TableObjectOperation.CREATE:
                reason = (
                    "Snowflake renames a sequence only with ALTER SEQUENCE ... RENAME TO, "
                    "which has no expression node here; another sequence change also has "
                    "no expression in this request, so issue it as a separate statement"
                )
                return AlterTableSuggestion(
                    status=SuggestionAnswerStatus.REFUSED,
                    state=SuggestionValueState.ABSENT,
                    alternatives=(ChangePointFallback.OTHER_CLAUSE,),
                    reason=reason,
                    property_reports=suggestion_property_reports(
                        tuple(item.value for item in request.requested),
                        (),
                        {
                            item.value: "a sequence rename/alter has no expression node"
                            for item in request.requested
                        },
                    ),
                )
            target = sequence.new_name or sequence.name
            if not target:
                reason = "a CREATE sequence needs a sequence name"
                return AlterTableSuggestion(
                    status=SuggestionAnswerStatus.REFUSED,
                    state=SuggestionValueState.ABSENT,
                    alternatives=(ChangePointFallback.SUPPLY_FIELD,),
                    reason=reason,
                    property_reports=suggestion_property_reports(
                        tuple(item.value for item in request.requested),
                        (),
                        {item.value: reason for item in request.requested},
                    ),
                )
            sequence_create.append(
                AlterStep(
                    AlterStepRole.SEQUENCE_CREATE,
                    CreateSequenceStatement(self, Sequence(self, target)),
                    target=target,
                )
            )

        for column in request.columns:
            if column.operation is TableObjectOperation.REORDER:
                reason = (
                    "Snowflake ALTER TABLE has no column-position clause; recreate "
                    "the table in the new column order"
                )
                return AlterTableSuggestion(
                    status=SuggestionAnswerStatus.REFUSED,
                    state=SuggestionValueState.ABSENT,
                    alternatives=(ChangePointFallback.REBUILD,),
                    reason=reason,
                    property_reports=suggestion_property_reports(
                        tuple(item.value for item in request.requested),
                        (),
                        {item.value: reason for item in request.requested},
                    ),
                )
            if column.operation is TableObjectOperation.DROP:
                column_drops.append(
                    AlterStep(
                        AlterStepRole.DROP_COLUMN,
                        AlterTableStatement(self, table, DropColumnAction(self, column.name)),
                        target=column.name,
                    )
                )
                continue
            if column.operation is TableObjectOperation.RENAME:
                if not self.supports_rename_column():
                    reason = "Snowflake does not support RENAME COLUMN"
                    return AlterTableSuggestion(
                        status=SuggestionAnswerStatus.REFUSED,
                        state=SuggestionValueState.ABSENT,
                        alternatives=(ChangePointFallback.OTHER_CLAUSE,),
                        reason=reason,
                        property_reports=suggestion_property_reports(
                            tuple(item.value for item in request.requested),
                            (),
                            {item.value: reason for item in request.requested},
                        ),
                    )
                column_renames.append(
                    AlterStep(
                        AlterStepRole.RENAME_COLUMN,
                        AlterTableStatement(
                            self,
                            table,
                            RenameColumnAction(
                                self,
                                old_name=column.name,
                                new_name=column.new_name,
                            ),
                        ),
                        target=column.new_name,
                    )
                )
                continue
            if column.operation is TableObjectOperation.CREATE:
                if not isinstance(column.new_declaration, ColumnDefinition):
                    reason = "an added column needs its ColumnDefinition declaration"
                    return AlterTableSuggestion(
                        status=SuggestionAnswerStatus.REFUSED,
                        state=SuggestionValueState.ABSENT,
                        alternatives=(ChangePointFallback.SUPPLY_DECLARATION,),
                        reason=reason,
                        property_reports=suggestion_property_reports(
                            tuple(item.value for item in request.requested),
                            (),
                            {item.value: reason for item in request.requested},
                        ),
                    )
                column_adds.append(
                    AlterStep(
                        AlterStepRole.ADD_COLUMN,
                        AlterTableStatement(
                            self, table, AddColumnAction(self, column.new_declaration)
                        ),
                        target=column.name,
                    )
                )
                continue
            if column.operation is not TableObjectOperation.ALTER:
                reason = f"unsupported column operation {column.operation.value}"
                return AlterTableSuggestion(
                    status=SuggestionAnswerStatus.REFUSED,
                    state=SuggestionValueState.ABSENT,
                    alternatives=(ChangePointFallback.MIGRATION,),
                    reason=reason,
                    property_reports=suggestion_property_reports(
                        tuple(item.value for item in request.requested),
                        (),
                        {item.value: reason for item in request.requested},
                    ),
                )
            if not isinstance(column.new_declaration, ColumnDefinition):
                reason = "a modified column needs its new ColumnDefinition declaration"
                return AlterTableSuggestion(
                    status=SuggestionAnswerStatus.REFUSED,
                    state=SuggestionValueState.ABSENT,
                    alternatives=(ChangePointFallback.SUPPLY_DECLARATION,),
                    reason=reason,
                    property_reports=suggestion_property_reports(
                        tuple(item.value for item in request.requested),
                        (),
                        {item.value: reason for item in request.requested},
                    ),
                )
            if isinstance(column.old_declaration, ColumnDefinition):
                # ``MODIFY COLUMN`` re-spells the type, nullability and default
                # only.  Any other column property that changed, or changed
                # generated/key attributes, has no spelling on this action.
                expressed = (
                    ColumnNotNullConstraint,
                    ColumnNullableConstraint,
                    ColumnDefaultConstraint,
                )
                old_other = frozenset(
                    type(item.branch)
                    for item in column.old_declaration.constraints
                    if not isinstance(item.branch, expressed)
                )
                new_other = frozenset(
                    type(item.branch)
                    for item in column.new_declaration.constraints
                    if not isinstance(item.branch, expressed)
                )
                old_attributes = frozenset(type(item) for item in column.old_declaration.attributes)
                new_attributes = frozenset(type(item) for item in column.new_declaration.attributes)
                generated_changed = (column.old_declaration.generated_expression is None) != (
                    column.new_declaration.generated_expression is None
                )
                if old_other != new_other or old_attributes != new_attributes or generated_changed:
                    reason = (
                        "MODIFY COLUMN re-spells only the column type, nullability and "
                        "default; another column property changed and needs a table "
                        "constraint ALTER or a migration"
                    )
                    return AlterTableSuggestion(
                        status=SuggestionAnswerStatus.REFUSED,
                        state=SuggestionValueState.ABSENT,
                        alternatives=(ChangePointFallback.MIGRATION,),
                        reason=reason,
                        property_reports=suggestion_property_reports(
                            tuple(item.value for item in request.requested),
                            (),
                            {item.value: reason for item in request.requested},
                        ),
                    )
            column_modifies.append(
                AlterStep(
                    AlterStepRole.MODIFY_COLUMN,
                    AlterTableStatement(
                        self,
                        table,
                        self.alter_column_type_action(
                            column.old_declaration, column.new_declaration
                        ),
                    ),
                    target=column.name,
                )
            )

        constraint_shapes = tuple(
            ([request.primary_key] if request.primary_key is not None else [])
            + list(request.constraints)
        )
        for constraint in constraint_shapes:
            target = constraint.name or str(constraint.kind)
            if constraint.operation in (
                TableObjectOperation.DROP,
                TableObjectOperation.ALTER,
                TableObjectOperation.RENAME,
            ):
                old = constraint.old_declaration
                if not isinstance(old, TableConstraint):
                    reason = (
                        "a dropped or redefined constraint needs its live "
                        "old_declaration TableConstraint"
                    )
                    return AlterTableSuggestion(
                        status=SuggestionAnswerStatus.REFUSED,
                        state=SuggestionValueState.ABSENT,
                        alternatives=(ChangePointFallback.SUPPLY_DECLARATION,),
                        reason=reason,
                        property_reports=suggestion_property_reports(
                            tuple(item.value for item in request.requested),
                            (),
                            {item.value: reason for item in request.requested},
                        ),
                    )
                branch = old.branch
                if (
                    isinstance(
                        branch,
                        (
                            TablePrimaryKeyConstraint,
                            TableUniqueConstraint,
                            TableForeignKeyConstraint,
                        ),
                    )
                    and branch.columns
                ):
                    action = DropTableConstraintAction(self, constraint=old)
                elif old.name:
                    action = DropTableConstraintAction(self, old.name)
                else:
                    reason = (
                        "this old constraint has no name and no kind/column list Snowflake "
                        "can drop; rebuild the table or give the constraint a name"
                    )
                    return AlterTableSuggestion(
                        status=SuggestionAnswerStatus.REFUSED,
                        state=SuggestionValueState.ABSENT,
                        alternatives=(
                            ChangePointFallback.REBUILD,
                            ChangePointFallback.SUPPLY_FIELD,
                        ),
                        reason=reason,
                        property_reports=suggestion_property_reports(
                            tuple(item.value for item in request.requested),
                            (),
                            {item.value: reason for item in request.requested},
                        ),
                    )
                role = (
                    AlterStepRole.DROP_DEPENDENT_CONSTRAINT
                    if isinstance(branch, TableForeignKeyConstraint)
                    else AlterStepRole.DROP_CONSTRAINT
                )
                constraint_drops.append(
                    AlterStep(
                        role,
                        AlterTableStatement(self, table, action),
                        target=target,
                    )
                )
            if constraint.operation is TableObjectOperation.DROP:
                continue
            if constraint.operation is TableObjectOperation.RENAME:
                reason = (
                    "Snowflake spells a constraint rename as RENAME CONSTRAINT ... TO "
                    "...; there is no expression node for it, so issue it as a separate "
                    "statement"
                )
                return AlterTableSuggestion(
                    status=SuggestionAnswerStatus.REFUSED,
                    state=SuggestionValueState.ABSENT,
                    alternatives=(ChangePointFallback.OTHER_CLAUSE,),
                    reason=reason,
                    property_reports=suggestion_property_reports(
                        tuple(item.value for item in request.requested),
                        (),
                        {item.value: reason for item in request.requested},
                    ),
                )
            new = constraint.declaration
            if not isinstance(new, TableConstraint):
                reason = "an added constraint needs its live TableConstraint declaration"
                return AlterTableSuggestion(
                    status=SuggestionAnswerStatus.REFUSED,
                    state=SuggestionValueState.ABSENT,
                    alternatives=(ChangePointFallback.SUPPLY_DECLARATION,),
                    reason=reason,
                    property_reports=suggestion_property_reports(
                        tuple(item.value for item in request.requested),
                        (),
                        {item.value: reason for item in request.requested},
                    ),
                )
            new_branch = new.branch
            if isinstance(new_branch, TableCheckConstraint):
                reason = (
                    "ALTER TABLE ADD CHECK needs ENABLE NOVALIDATE, which the constraint "
                    "node does not carry; rebuild the table"
                )
                return AlterTableSuggestion(
                    status=SuggestionAnswerStatus.REFUSED,
                    state=SuggestionValueState.ABSENT,
                    alternatives=(ChangePointFallback.REBUILD,),
                    reason=reason,
                    property_reports=suggestion_property_reports(
                        tuple(item.value for item in request.requested),
                        (),
                        {item.value: reason for item in request.requested},
                    ),
                )
            if not isinstance(
                new_branch,
                (TablePrimaryKeyConstraint, TableUniqueConstraint, TableForeignKeyConstraint),
            ):
                reason = "this constraint kind has no ALTER TABLE ADD spelling in Snowflake"
                return AlterTableSuggestion(
                    status=SuggestionAnswerStatus.REFUSED,
                    state=SuggestionValueState.ABSENT,
                    alternatives=(ChangePointFallback.REBUILD,),
                    reason=reason,
                    property_reports=suggestion_property_reports(
                        tuple(item.value for item in request.requested),
                        (),
                        {item.value: reason for item in request.requested},
                    ),
                )
            if not self.supports_add_constraint():
                reason = "Snowflake does not support ALTER TABLE ADD CONSTRAINT"
                return AlterTableSuggestion(
                    status=SuggestionAnswerStatus.REFUSED,
                    state=SuggestionValueState.ABSENT,
                    alternatives=(ChangePointFallback.REBUILD,),
                    reason=reason,
                    property_reports=suggestion_property_reports(
                        tuple(item.value for item in request.requested),
                        (),
                        {item.value: reason for item in request.requested},
                    ),
                )
            if new.name and not self.supports_constraint_naming():
                reason = "Snowflake cannot name this constraint in ADD CONSTRAINT"
                return AlterTableSuggestion(
                    status=SuggestionAnswerStatus.REFUSED,
                    state=SuggestionValueState.ABSENT,
                    alternatives=(ChangePointFallback.SUPPLY_FIELD,),
                    reason=reason,
                    property_reports=suggestion_property_reports(
                        tuple(item.value for item in request.requested),
                        (),
                        {item.value: reason for item in request.requested},
                    ),
                )
            if (
                new.enforced
                or new.not_enforced
                or new.deferrable
                or new.not_deferrable
                or new.initially_deferred
                or new.initially_immediate
            ):
                reason = (
                    "Snowflake declines the enforcement/deferral traits on this " "ADD CONSTRAINT"
                )
                return AlterTableSuggestion(
                    status=SuggestionAnswerStatus.REFUSED,
                    state=SuggestionValueState.ABSENT,
                    alternatives=(ChangePointFallback.REBUILD,),
                    reason=reason,
                    property_reports=suggestion_property_reports(
                        tuple(item.value for item in request.requested),
                        (),
                        {item.value: reason for item in request.requested},
                    ),
                )
            if new.validation is not None and new.validation is not ConstraintValidation.VALIDATE:
                reason = "Snowflake declines the NOT VALID spelling on ADD CONSTRAINT"
                return AlterTableSuggestion(
                    status=SuggestionAnswerStatus.REFUSED,
                    state=SuggestionValueState.ABSENT,
                    alternatives=(ChangePointFallback.REBUILD,),
                    reason=reason,
                    property_reports=suggestion_property_reports(
                        tuple(item.value for item in request.requested),
                        (),
                        {item.value: reason for item in request.requested},
                    ),
                )
            if not new_branch.columns:
                reason = "this ADD CONSTRAINT needs a column list Snowflake's grammar requires"
                return AlterTableSuggestion(
                    status=SuggestionAnswerStatus.REFUSED,
                    state=SuggestionValueState.ABSENT,
                    alternatives=(ChangePointFallback.SUPPLY_FIELD,),
                    reason=reason,
                    property_reports=suggestion_property_reports(
                        tuple(item.value for item in request.requested),
                        (),
                        {item.value: reason for item in request.requested},
                    ),
                )
            if isinstance(new_branch, TableForeignKeyConstraint):
                referenced_table, referenced_columns = new_branch.references
                if referenced_table is None or not referenced_columns:
                    reason = "this FOREIGN KEY needs the table and columns it references"
                    return AlterTableSuggestion(
                        status=SuggestionAnswerStatus.REFUSED,
                        state=SuggestionValueState.ABSENT,
                        alternatives=(ChangePointFallback.SUPPLY_DECLARATION,),
                        reason=reason,
                        property_reports=suggestion_property_reports(
                            tuple(item.value for item in request.requested),
                            (),
                            {item.value: reason for item in request.requested},
                        ),
                    )
            constraint_adds.append(
                AlterStep(
                    AlterStepRole.ADD_CONSTRAINT,
                    AlterTableStatement(self, table, AddTableConstraintAction(self, new)),
                    target=constraint.new_name or target,
                )
            )

        for comment in request.comments:
            if comment.target is CommentTarget.COLUMN:
                if not comment.column:
                    reason = "a column comment change needs a column name"
                    return AlterTableSuggestion(
                        status=SuggestionAnswerStatus.REFUSED,
                        state=SuggestionValueState.ABSENT,
                        alternatives=(ChangePointFallback.SUPPLY_FIELD,),
                        reason=reason,
                        property_reports=suggestion_property_reports(
                            tuple(item.value for item in request.requested),
                            (),
                            {item.value: reason for item in request.requested},
                        ),
                    )
                object_type = CommentObjectType.COLUMN
                column = comment.column
                target = column
            else:
                object_type = CommentObjectType.TABLE
                column = None
                target = "table"
            if comment.operation is TableObjectOperation.DROP or comment.clear:
                text = None
            elif comment.new_text is not None:
                text = comment.new_text
            elif comment.old_text is not None:
                # The full old -> new declaration lost its comment but did not
                # mark ``clear``; the difference is the clear.
                text = None
            else:
                reason = "the comment change carries no text and is not marked clear"
                return AlterTableSuggestion(
                    status=SuggestionAnswerStatus.REFUSED,
                    state=SuggestionValueState.ABSENT,
                    alternatives=(ChangePointFallback.SUPPLY_FIELD,),
                    reason=reason,
                    property_reports=suggestion_property_reports(
                        tuple(item.value for item in request.requested),
                        (),
                        {item.value: reason for item in request.requested},
                    ),
                )
            comment_steps.append(
                AlterStep(
                    AlterStepRole.COMMENT,
                    CommentOnStatement(self, object_type, table, text, column=column),
                    target=target,
                )
            )

        if request.rename:
            if not self.supports_rename_table():
                reason = "Snowflake does not support ALTER TABLE RENAME TO"
                return AlterTableSuggestion(
                    status=SuggestionAnswerStatus.REFUSED,
                    state=SuggestionValueState.ABSENT,
                    alternatives=(ChangePointFallback.OTHER_CLAUSE,),
                    reason=reason,
                    property_reports=suggestion_property_reports(
                        tuple(item.value for item in request.requested),
                        (),
                        {item.value: reason for item in request.requested},
                    ),
                )
            table_rename.append(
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
            sequence_create
            + constraint_drops
            + column_drops
            + column_renames
            + column_modifies
            + column_adds
            + constraint_adds
            + comment_steps
            + sequence_drop
            + table_rename
        )
        honoured = tuple(item.value for item in request.requested)
        if not steps:
            return AlterTableSuggestion(
                status=SuggestionAnswerStatus.SATISFIED,
                state=SuggestionValueState.ABSENT,
                property_reports=suggestion_property_reports(honoured, honoured),
            )
        payload = tuple(step.statement for step in steps if step.statement is not None)
        if len(payload) != len(steps):
            reason = (
                "a planned ALTER step has no expression payload; the chain cannot "
                "be executed and needs a migration"
            )
            return AlterTableSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                alternatives=(ChangePointFallback.MIGRATION,),
                reason=reason,
                property_reports=suggestion_property_reports(
                    honoured, (), {name: reason for name in honoured}
                ),
            )
        requires_data = any(
            column.needs_backfill or column.data_change for column in request.columns
        )
        transactional = dialect_transactional_ddl(self)
        return AlterTableSuggestion(
            status=SuggestionAnswerStatus.SATISFIED,
            state=SuggestionValueState.VALUED,
            steps=steps,
            statements=payload,
            ordered=True,
            failure_policy=failure_policy(transactional, len(steps)),
            advisories=chain_advisories(transactional, len(steps)),
            property_reports=suggestion_property_reports(honoured, honoured),
            requires_data=requires_data,
        )
