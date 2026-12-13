# src/rhosocial/activerecord/backend/impl/snowflake/suggestion/alter_constraint_suggestion.py
"""Snowflake's per-operation ALTER INDEX / CONSTRAINT / PRIMARY KEY suggestions.

Snowflake has no secondary indexes on standard tables (the plain index DDL is
hybrid-table only), so every index operation is refused with the migration
route.

Constraints are real ALTER TABLE objects: ``ADD CONSTRAINT`` and a drop by
name or by kind are native, while a rename has no expression node.  ``ADD
CHECK`` is refused because Snowflake's grammar needs ``ENABLE NOVALIDATE``,
which the constraint node does not carry.  A primary-key change is composed of
the drop and the add this backend already spells.

One operation, one protocol, one method, one value; the family shares this
module, not a method.
"""

from __future__ import annotations

from ....expression.objects import Table
from ....expression.statements import (
    AddTableConstraintAction,
    AlterTableStatement,
    ConstraintValidation,
    DropTableConstraintAction,
    TableCheckConstraint,
    TableConstraint,
    TableForeignKeyConstraint,
    TablePrimaryKeyConstraint,
    TableUniqueConstraint,
)
from ....suggestion import (
    AlterAddConstraintRequest,
    AlterAddConstraintSuggestion,
    AlterAddIndexRequest,
    AlterAddIndexSuggestion,
    AlterAddPrimaryKeyRequest,
    AlterAddPrimaryKeySuggestion,
    AlterDropConstraintRequest,
    AlterDropConstraintSuggestion,
    AlterDropIndexRequest,
    AlterDropIndexSuggestion,
    AlterDropPrimaryKeyRequest,
    AlterDropPrimaryKeySuggestion,
    AlterRenameConstraintRequest,
    AlterRenameConstraintSuggestion,
    AlterRenameIndexRequest,
    AlterRenameIndexSuggestion,
    AlterStep,
    AlterStepRole,
    ChangePointFallback,
)
from ._alter_common import _refused, _valued

__all__ = ["SnowflakeAlterConstraintSuggestionMixin"]

#: The constraint branches Snowflake can add and drop by kind.
_SPELLABLE = (TablePrimaryKeyConstraint, TableUniqueConstraint, TableForeignKeyConstraint)

#: The reason every index operation carries on a standard table.
_NO_INDEX = "Snowflake standard tables have no secondary indexes; index DDL is " "hybrid-table only"


def _table_reference_refusal(request, value_class):
    return _refused(
        request,
        value_class,
        reason="ALTER TABLE needs an expression Table reference",
        fallbacks=(ChangePointFallback.SUPPLY_DECLARATION,),
    )


class SnowflakeAlterConstraintSuggestionMixin:
    """Answer each index, constraint and primary-key operation on its own."""

    # ------------------------------------------------------------------ #
    # Indexes: no plain-index mechanism on standard tables.
    # ------------------------------------------------------------------ #

    def suggest_alter_add_index(self, request: AlterAddIndexRequest) -> AlterAddIndexSuggestion:
        return _refused(
            request,
            AlterAddIndexSuggestion,
            reason=_NO_INDEX,
            fallbacks=(ChangePointFallback.MIGRATION,),
        )

    def suggest_alter_drop_index(self, request: AlterDropIndexRequest) -> AlterDropIndexSuggestion:
        return _refused(
            request,
            AlterDropIndexSuggestion,
            reason=_NO_INDEX,
            fallbacks=(ChangePointFallback.MIGRATION,),
        )

    def suggest_alter_rename_index(
        self, request: AlterRenameIndexRequest
    ) -> AlterRenameIndexSuggestion:
        return _refused(
            request,
            AlterRenameIndexSuggestion,
            reason=_NO_INDEX,
            fallbacks=(ChangePointFallback.MIGRATION,),
        )

    # ------------------------------------------------------------------ #
    # Constraints.
    # ------------------------------------------------------------------ #

    def _constraint_add_refusal(
        self,
        request,
        value_class,
        declaration,
        *,
        primary_key_only: bool = False,
    ):
        """The shared refusal for an ADD CONSTRAINT declaration, or None."""
        if not isinstance(declaration, TableConstraint):
            return _refused(
                request,
                value_class,
                reason="an added constraint needs its live TableConstraint declaration",
                fallbacks=(ChangePointFallback.SUPPLY_DECLARATION,),
            )
        branch = declaration.branch
        if primary_key_only and not isinstance(branch, TablePrimaryKeyConstraint):
            return _refused(
                request,
                value_class,
                reason="ADD PRIMARY KEY needs a TablePrimaryKeyConstraint declaration",
                fallbacks=(ChangePointFallback.SUPPLY_DECLARATION,),
            )
        if isinstance(branch, TableCheckConstraint):
            return _refused(
                request,
                value_class,
                reason=(
                    "ALTER TABLE ADD CHECK needs ENABLE NOVALIDATE, which the constraint "
                    "node does not carry; rebuild the table"
                ),
                fallbacks=(ChangePointFallback.REBUILD,),
            )
        if not isinstance(branch, _SPELLABLE):
            return _refused(
                request,
                value_class,
                reason="this constraint kind has no ALTER TABLE ADD spelling in Snowflake",
                fallbacks=(ChangePointFallback.REBUILD,),
            )
        if not self.supports_add_constraint():
            return _refused(
                request,
                value_class,
                reason="Snowflake does not support ALTER TABLE ADD CONSTRAINT",
                fallbacks=(ChangePointFallback.REBUILD,),
            )
        if declaration.name and not self.supports_constraint_naming():
            return _refused(
                request,
                value_class,
                reason="Snowflake cannot name this constraint in ADD CONSTRAINT",
                fallbacks=(ChangePointFallback.SUPPLY_FIELD,),
            )
        if (
            declaration.enforced
            or declaration.not_enforced
            or declaration.deferrable
            or declaration.not_deferrable
            or declaration.initially_deferred
            or declaration.initially_immediate
        ):
            return _refused(
                request,
                value_class,
                reason="Snowflake declines the enforcement/deferral traits on this ADD CONSTRAINT",
                fallbacks=(ChangePointFallback.REBUILD,),
            )
        if (
            declaration.validation is not None
            and declaration.validation is not ConstraintValidation.VALIDATE
        ):
            return _refused(
                request,
                value_class,
                reason="Snowflake declines the NOT VALID spelling on ADD CONSTRAINT",
                fallbacks=(ChangePointFallback.REBUILD,),
            )
        if not branch.columns:
            return _refused(
                request,
                value_class,
                reason="this ADD CONSTRAINT needs a column list Snowflake's grammar requires",
                fallbacks=(ChangePointFallback.SUPPLY_FIELD,),
            )
        if isinstance(branch, TableForeignKeyConstraint):
            referenced_table, referenced_columns = branch.references
            if referenced_table is None or not referenced_columns:
                return _refused(
                    request,
                    value_class,
                    reason="this FOREIGN KEY needs the table and columns it references",
                    fallbacks=(ChangePointFallback.SUPPLY_DECLARATION,),
                )
        return None

    def suggest_alter_add_constraint(
        self, request: AlterAddConstraintRequest
    ) -> AlterAddConstraintSuggestion:
        table = request.table
        if not isinstance(table, Table):
            return _table_reference_refusal(request, AlterAddConstraintSuggestion)
        refusal = self._constraint_add_refusal(
            request, AlterAddConstraintSuggestion, request.declaration
        )
        if refusal is not None:
            return refusal
        declaration = request.declaration
        step = AlterStep(
            AlterStepRole.ADD_CONSTRAINT,
            AlterTableStatement(self, table, AddTableConstraintAction(self, declaration)),
            target=declaration.name,
        )
        return _valued(self, request, AlterAddConstraintSuggestion, (step,))

    def suggest_alter_drop_constraint(
        self, request: AlterDropConstraintRequest
    ) -> AlterDropConstraintSuggestion:
        table = request.table
        if not isinstance(table, Table):
            return _table_reference_refusal(request, AlterDropConstraintSuggestion)
        old = request.old_declaration
        if not isinstance(old, TableConstraint):
            return _refused(
                request,
                AlterDropConstraintSuggestion,
                reason=("a dropped constraint needs its live old_declaration TableConstraint"),
                fallbacks=(ChangePointFallback.SUPPLY_DECLARATION,),
            )
        branch = old.branch
        if isinstance(branch, _SPELLABLE) and branch.columns:
            action = DropTableConstraintAction(self, constraint=old)
        elif old.name:
            action = DropTableConstraintAction(self, old.name)
        elif request.name:
            action = DropTableConstraintAction(self, request.name)
        else:
            return _refused(
                request,
                AlterDropConstraintSuggestion,
                reason=(
                    "this old constraint has no name and no kind/column list Snowflake "
                    "can drop; rebuild the table or give the constraint a name"
                ),
                fallbacks=(
                    ChangePointFallback.REBUILD,
                    ChangePointFallback.SUPPLY_FIELD,
                ),
            )
        role = (
            AlterStepRole.DROP_DEPENDENT_CONSTRAINT
            if isinstance(branch, TableForeignKeyConstraint)
            else AlterStepRole.DROP_CONSTRAINT
        )
        step = AlterStep(
            role,
            AlterTableStatement(self, table, action),
            target=old.name or request.name,
        )
        return _valued(self, request, AlterDropConstraintSuggestion, (step,))

    def suggest_alter_rename_constraint(
        self, request: AlterRenameConstraintRequest
    ) -> AlterRenameConstraintSuggestion:
        table = request.table
        if not isinstance(table, Table):
            return _table_reference_refusal(request, AlterRenameConstraintSuggestion)
        return _refused(
            request,
            AlterRenameConstraintSuggestion,
            reason=(
                "Snowflake spells a constraint rename as RENAME CONSTRAINT ... TO ...; "
                "there is no expression node for it, so issue it as a separate statement"
            ),
            fallbacks=(ChangePointFallback.OTHER_CLAUSE,),
        )

    # ------------------------------------------------------------------ #
    # Primary key: the same add/drop the constraint family spells.
    # ------------------------------------------------------------------ #

    def suggest_alter_add_primary_key(
        self, request: AlterAddPrimaryKeyRequest
    ) -> AlterAddPrimaryKeySuggestion:
        table = request.table
        if not isinstance(table, Table):
            return _table_reference_refusal(request, AlterAddPrimaryKeySuggestion)
        refusal = self._constraint_add_refusal(
            request,
            AlterAddPrimaryKeySuggestion,
            request.declaration,
            primary_key_only=True,
        )
        if refusal is not None:
            return refusal
        declaration = request.declaration
        step = AlterStep(
            AlterStepRole.ADD_CONSTRAINT,
            AlterTableStatement(self, table, AddTableConstraintAction(self, declaration)),
            target=declaration.name or "primary_key",
        )
        return _valued(self, request, AlterAddPrimaryKeySuggestion, (step,))

    def suggest_alter_drop_primary_key(
        self, request: AlterDropPrimaryKeyRequest
    ) -> AlterDropPrimaryKeySuggestion:
        table = request.table
        if not isinstance(table, Table):
            return _table_reference_refusal(request, AlterDropPrimaryKeySuggestion)
        old = request.old_declaration
        if isinstance(old, TableConstraint):
            if isinstance(old.branch, TablePrimaryKeyConstraint) and old.branch.columns:
                action = DropTableConstraintAction(self, constraint=old)
            elif old.name:
                action = DropTableConstraintAction(self, old.name)
            elif request.name:
                action = DropTableConstraintAction(self, request.name)
            else:
                return _refused(
                    request,
                    AlterDropPrimaryKeySuggestion,
                    reason=(
                        "this primary key has no name and no column list Snowflake can "
                        "drop; rebuild the table or give the key a name"
                    ),
                    fallbacks=(
                        ChangePointFallback.REBUILD,
                        ChangePointFallback.SUPPLY_FIELD,
                    ),
                )
        elif request.name:
            action = DropTableConstraintAction(self, request.name)
        else:
            return _refused(
                request,
                AlterDropPrimaryKeySuggestion,
                reason=(
                    "a primary-key drop needs the live old_declaration or the " "constraint name"
                ),
                fallbacks=(ChangePointFallback.SUPPLY_DECLARATION,),
            )
        step = AlterStep(
            AlterStepRole.DROP_CONSTRAINT,
            AlterTableStatement(self, table, action),
            target=request.name or (old.name if isinstance(old, TableConstraint) else None),
        )
        return _valued(self, request, AlterDropPrimaryKeySuggestion, (step,))
