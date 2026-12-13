# src/rhosocial/activerecord/backend/impl/snowflake/suggestion/alter_column_suggestion.py
"""Snowflake's per-operation ALTER COLUMN suggestions.

Snowflake spells an in-place column change with ``ADD COLUMN``, ``DROP COLUMN``,
``RENAME COLUMN`` and ``MODIFY COLUMN``.  ``MODIFY COLUMN`` re-specifies the
whole column, so a type, nullability or default change all ride the same
action; any other changed column property has no spelling on it and is refused.

``ALTER TABLE`` has no column-position clause, so adding at a position and
reordering are refused with the rebuild route.

One operation, one protocol, one method, one value: the mixin carries five
methods because the five column operations share this table's one grammar, but
each is answered separately.
"""

from __future__ import annotations

from ....expression.objects import Table
from ....expression.statements import (
    AddColumnAction,
    AlterTableStatement,
    AutoIncrementClause,
    ColumnDefaultConstraint,
    ColumnDefinition,
    ColumnForeignKeyConstraint,
    ColumnNotNullConstraint,
    ColumnNullableConstraint,
    ColumnPrimaryKeyConstraint,
    ColumnUniqueConstraint,
    DropColumnAction,
    IdentityClause,
    RenameColumnAction,
)
from ....suggestion import (
    AlterAddColumnRequest,
    AlterAddColumnSuggestion,
    AlterDropColumnRequest,
    AlterDropColumnSuggestion,
    AlterModifyColumnRequest,
    AlterModifyColumnSuggestion,
    AlterRenameColumnRequest,
    AlterRenameColumnSuggestion,
    AlterReorderColumnRequest,
    AlterReorderColumnSuggestion,
    AlterStep,
    AlterStepRole,
    ChangePointFallback,
)
from ._alter_common import _refused, _valued

__all__ = ["SnowflakeAlterColumnSuggestionMixin"]

#: Column constraint branches that ``MODIFY COLUMN`` can re-spell inline.
_MODIFY_EXPRESSED = (
    ColumnNotNullConstraint,
    ColumnNullableConstraint,
    ColumnDefaultConstraint,
)

#: Column clauses Snowflake refuses beside ``ADD COLUMN IF NOT EXISTS``.
_IF_NOT_EXISTS_FORBIDDEN = (
    ColumnDefaultConstraint,
    ColumnPrimaryKeyConstraint,
    ColumnForeignKeyConstraint,
    ColumnUniqueConstraint,
)
_IF_NOT_EXISTS_FORBIDDEN_ATTRIBUTES = (IdentityClause, AutoIncrementClause)


def _table_reference_refusal(request, value_class):
    """The shared refusal for a request without an expression Table."""
    return _refused(
        request,
        value_class,
        reason="ALTER TABLE needs an expression Table reference",
        fallbacks=(ChangePointFallback.SUPPLY_DECLARATION,),
    )


class SnowflakeAlterColumnSuggestionMixin:
    """Answer each column operation of ``ALTER TABLE`` on its own."""

    def suggest_alter_add_column(self, request: AlterAddColumnRequest) -> AlterAddColumnSuggestion:
        table = request.table
        if not isinstance(table, Table):
            return _table_reference_refusal(request, AlterAddColumnSuggestion)
        declaration = request.declaration
        if not isinstance(declaration, ColumnDefinition):
            return _refused(
                request,
                AlterAddColumnSuggestion,
                reason="an added column needs its ColumnDefinition declaration",
                fallbacks=(ChangePointFallback.SUPPLY_DECLARATION,),
            )
        if request.position is not None:
            return _refused(
                request,
                AlterAddColumnSuggestion,
                reason=(
                    "Snowflake ALTER TABLE has no column-position clause; recreate "
                    "the table in the new column order"
                ),
                fallbacks=(ChangePointFallback.REBUILD,),
            )
        if request.if_not_exists and (
            any(
                type(constraint.branch) in _IF_NOT_EXISTS_FORBIDDEN
                for constraint in declaration.constraints
            )
            or any(
                isinstance(attribute, _IF_NOT_EXISTS_FORBIDDEN_ATTRIBUTES)
                for attribute in declaration.attributes
            )
        ):
            return _refused(
                request,
                AlterAddColumnSuggestion,
                reason=(
                    "Snowflake cannot combine ADD COLUMN IF NOT EXISTS with "
                    "DEFAULT/AUTOINCREMENT/IDENTITY/UNIQUE/PRIMARY KEY/FOREIGN KEY; "
                    "pre-check information_schema.COLUMNS instead"
                ),
                fallbacks=(ChangePointFallback.OTHER_CLAUSE,),
            )
        step = AlterStep(
            AlterStepRole.ADD_COLUMN,
            AlterTableStatement(
                self,
                table,
                AddColumnAction(self, declaration, if_not_exists=request.if_not_exists or None),
            ),
            target=declaration.name,
        )
        return _valued(self, request, AlterAddColumnSuggestion, (step,))

    def suggest_alter_drop_column(
        self, request: AlterDropColumnRequest
    ) -> AlterDropColumnSuggestion:
        table = request.table
        if not isinstance(table, Table):
            return _table_reference_refusal(request, AlterDropColumnSuggestion)
        if not self.supports_drop_column():
            return _refused(
                request,
                AlterDropColumnSuggestion,
                reason="Snowflake cannot drop a column with ALTER TABLE",
                fallbacks=(ChangePointFallback.MIGRATION,),
            )
        if request.if_exists and not self.supports_drop_column_if_exists():
            return _refused(
                request,
                AlterDropColumnSuggestion,
                reason="Snowflake does not support DROP COLUMN IF EXISTS",
                fallbacks=(ChangePointFallback.OTHER_CLAUSE,),
            )
        step = AlterStep(
            AlterStepRole.DROP_COLUMN,
            AlterTableStatement(
                self,
                table,
                DropColumnAction(self, request.name, if_exists=request.if_exists or None),
            ),
            target=request.name,
        )
        return _valued(self, request, AlterDropColumnSuggestion, (step,))

    def suggest_alter_rename_column(
        self, request: AlterRenameColumnRequest
    ) -> AlterRenameColumnSuggestion:
        table = request.table
        if not isinstance(table, Table):
            return _table_reference_refusal(request, AlterRenameColumnSuggestion)
        if not self.supports_rename_column():
            return _refused(
                request,
                AlterRenameColumnSuggestion,
                reason="Snowflake does not support RENAME COLUMN",
                fallbacks=(ChangePointFallback.OTHER_CLAUSE,),
            )
        step = AlterStep(
            AlterStepRole.RENAME_COLUMN,
            AlterTableStatement(
                self,
                table,
                RenameColumnAction(self, old_name=request.name, new_name=request.new_name),
            ),
            target=request.new_name,
        )
        return _valued(self, request, AlterRenameColumnSuggestion, (step,))

    def suggest_alter_modify_column(
        self, request: AlterModifyColumnRequest
    ) -> AlterModifyColumnSuggestion:
        table = request.table
        if not isinstance(table, Table):
            return _table_reference_refusal(request, AlterModifyColumnSuggestion)
        new_declaration = request.new_declaration
        if not isinstance(new_declaration, ColumnDefinition):
            return _refused(
                request,
                AlterModifyColumnSuggestion,
                reason="a modified column needs its new ColumnDefinition declaration",
                fallbacks=(ChangePointFallback.SUPPLY_DECLARATION,),
            )
        old_declaration = request.old_declaration
        if isinstance(old_declaration, ColumnDefinition):
            # ``MODIFY COLUMN`` re-spells the type, nullability and default
            # only.  Any other column property that changed, or changed
            # generated/key attributes, has no spelling on this action.
            old_other = frozenset(
                type(item.branch)
                for item in old_declaration.constraints
                if not isinstance(item.branch, _MODIFY_EXPRESSED)
            )
            new_other = frozenset(
                type(item.branch)
                for item in new_declaration.constraints
                if not isinstance(item.branch, _MODIFY_EXPRESSED)
            )
            old_attributes = frozenset(type(item) for item in old_declaration.attributes)
            new_attributes = frozenset(type(item) for item in new_declaration.attributes)
            generated_changed = (old_declaration.generated_expression is None) != (
                new_declaration.generated_expression is None
            )
            if old_other != new_other or old_attributes != new_attributes or generated_changed:
                return _refused(
                    request,
                    AlterModifyColumnSuggestion,
                    reason=(
                        "MODIFY COLUMN re-spells only the column type, nullability and "
                        "default; another column property changed and needs a table "
                        "constraint ALTER or a migration"
                    ),
                    fallbacks=(ChangePointFallback.MIGRATION,),
                )
        step = AlterStep(
            AlterStepRole.MODIFY_COLUMN,
            AlterTableStatement(
                self,
                table,
                self.alter_column_type_action(old_declaration, new_declaration),
            ),
            target=request.name,
        )
        return _valued(
            self,
            request,
            AlterModifyColumnSuggestion,
            (step,),
            requires_data=request.needs_backfill or request.data_change,
        )

    def suggest_alter_reorder_column(
        self, request: AlterReorderColumnRequest
    ) -> AlterReorderColumnSuggestion:
        table = request.table
        if not isinstance(table, Table):
            return _table_reference_refusal(request, AlterReorderColumnSuggestion)
        return _refused(
            request,
            AlterReorderColumnSuggestion,
            reason=(
                "Snowflake ALTER TABLE has no column-position clause; recreate "
                "the table in the new column order"
            ),
            fallbacks=(ChangePointFallback.REBUILD,),
        )
