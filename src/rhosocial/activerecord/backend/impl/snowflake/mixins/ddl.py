# src/rhosocial/activerecord/backend/impl/snowflake/mixins/ddl.py
"""Snowflake ALTER TABLE column IF [NOT] EXISTS qualifier formatting."""

from typing import Tuple

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError
from rhosocial.activerecord.backend.expression.statements import (
    AddColumnAction,
    AlterColumnAction,
    AutoIncrementClause,
    ColumnDefaultConstraint,
    ColumnForeignKeyConstraint,
    ColumnPrimaryKeyConstraint,
    ColumnUniqueConstraint,
    DropColumnAction,
    DropTableConstraintAction,
    IdentityClause,
    TableCheckConstraint,
    TableConstraint,
    TableForeignKeyConstraint,
    TablePrimaryKeyConstraint,
    TableUniqueConstraint,
)


class SnowflakeAlterColumnModifierMixin:
    """Snowflake column qualifiers for ALTER TABLE actions.

    Snowflake supports ``ADD COLUMN IF NOT EXISTS`` and
    ``DROP COLUMN IF EXISTS``, but **not** ``DROP CONSTRAINT IF EXISTS``.

    Restriction: ``ADD COLUMN IF NOT EXISTS`` cannot be combined with
    DEFAULT/AUTOINCREMENT/IDENTITY/UNIQUE/PRIMARY KEY/FOREIGN KEY on the
    same column (per Snowflake documentation). When ``if_not_exists`` is
    requested together with one of those, ``UnsupportedFeatureError`` is
    raised. IDENTITY and AUTOINCREMENT are column *clauses* carried in
    ``ColumnDefinition.attributes``, not constraints, so they are checked
    separately.

    https://docs.snowflake.com/en/sql-reference/sql/alter-table
    """
    # Container: a statement / type aggregation, not one capability question.
    __capability_kind__ = "container"

    def supports_add_column_if_not_exists(self) -> bool:
        """Snowflake supports ``ADD COLUMN IF NOT EXISTS``."""
        return True

    def supports_drop_column_if_exists(self) -> bool:
        """Snowflake supports ``DROP COLUMN IF EXISTS``."""
        return True

    def supports_drop_constraint_if_exists(self) -> bool:
        """Snowflake does **not** support ``DROP CONSTRAINT IF EXISTS``.

        The ``constraintAction`` grammar is ``DROP { CONSTRAINT
        <constraint_name> | PRIMARY KEY | UNIQUE | FOREIGN KEY ( <col_name>
        ... ) } [ CASCADE | RESTRICT ]`` -- there is no ``IF EXISTS``
        qualifier on any branch, so the formatter refuses the request by
        name instead of dropping it.

        https://docs.snowflake.com/en/sql-reference/sql/alter-table
        """
        return False

    def supports_column_comment(self) -> bool:
        """Whether inline ``COMMENT 'text'`` in a column definition is
        supported.

        Snowflake formats column comments natively (the column-level
        ``COMMENT 'text'`` form), so the capability advertises True and the
        inline path is the formatting path. Declared on this mixin, which is
        composed before the generic ``DDLColumnMixin`` in the MRO.
        """
        return True

    def format_add_column_action(self, expr: AddColumnAction) -> Tuple[str, tuple]:
        if expr.if_not_exists is True:
            # The kinds Snowflake's documented restriction names: DEFAULT,
            # IDENTITY (which ``AUTO_INCREMENT`` is a spelling of here), PRIMARY
            # KEY, FOREIGN KEY and UNIQUE.  The constraint kinds are the
            # *branch classes* now -- ``ColumnConstraintType`` is gone -- so the
            # set is a set of classes.  IDENTITY/AUTOINCREMENT are column
            # clauses in ``ColumnDefinition.attributes``, not constraints, so
            # they are tested separately.
            forbidden = {
                ColumnDefaultConstraint,
                ColumnPrimaryKeyConstraint,
                ColumnForeignKeyConstraint,
                ColumnUniqueConstraint,
            }
            identity_clauses = (IdentityClause, AutoIncrementClause)
            if any(
                type(c.branch) in forbidden for c in expr.column.constraints
            ) or any(
                isinstance(attribute, identity_clauses)
                for attribute in expr.column.attributes
            ):
                raise UnsupportedFeatureError(
                    self.name,
                    "ADD COLUMN IF NOT EXISTS with DEFAULT/IDENTITY/PK/FK/UNIQUE",
                    suggestion="Snowflake does not allow IF NOT EXISTS when the column "
                               "also specifies DEFAULT/AUTOINCREMENT/IDENTITY/UNIQUE/PK/FK. "
                               "Pre-check information_schema.COLUMNS instead.",
                )
            column_sql, column_params = self.format_column_definition(expr.column)
            return f"ADD COLUMN IF NOT EXISTS {column_sql}", column_params
        column_sql, column_params = self.format_column_definition(expr.column)
        return f"ADD COLUMN {column_sql}", column_params

    def format_drop_column_action(self, expr: DropColumnAction) -> Tuple[str, tuple]:
        name = self.format_identifier(expr.column_name)
        if expr.if_exists is True:
            return f"DROP COLUMN IF EXISTS {name}", ()
        return f"DROP COLUMN {name}", ()

    #: The ``ALTER COLUMN`` property actions this action class carries.
    _ALTER_COLUMN_ACTIONS = (
        "DROP DEFAULT",
        "SET DEFAULT",
        "SET NOT NULL",
        "DROP NOT NULL",
        "SET DATA TYPE",
    )

    def format_alter_column_action(self, expr: AlterColumnAction) -> Tuple[str, tuple]:
        """Format (or refuse) Snowflake's ``ALTER COLUMN`` action.

        The reference grammar is::

            ALTER TABLE <name> { ALTER | MODIFY } [ ( ]
                  [ COLUMN ] <col> DROP DEFAULT
                , [ COLUMN ] <col> SET DEFAULT <seq_name>.NEXTVAL
                , [ COLUMN ] <col> { [ SET ] NOT NULL | DROP NOT NULL }
                , [ COLUMN ] <col> [ [ SET DATA ] TYPE ] <type>
                , [ COLUMN ] <col> COMMENT '<string>'
                , [ COLUMN ] <col> UNSET COMMENT
                [ , ... ]
                [ ) ]

        ``DROP DEFAULT``, ``SET NOT NULL`` and ``DROP NOT NULL`` go through the
        shared formatter: its spelling is exactly the clause above. ``SET
        DEFAULT`` is narrowed to the one value the grammar accepts, a sequence's
        ``NEXTVAL``. Adding a default or replacing a non-sequence default is not
        an ``ALTER COLUMN`` action at all -- it needs the full column
        re-specification ``MODIFY COLUMN <col> <type> DEFAULT <value>``, which
        carries the column type this action does not -- so that request is
        refused by name rather than formatted as SQL the server rejects.

        A raw operation word this action does not carry -- a masking or
        projection policy clause, a tag clause, or a word the grammar does not
        define -- is refused by name instead of being emitted verbatim.
        ``CASCADE`` is refused for the same reason: no ``ALTER COLUMN`` action
        in the grammar carries it.

        https://docs.snowflake.com/en/sql-reference/sql/alter-table-column
        """
        from rhosocial.activerecord.backend.expression.statements import (
            operation_spelling,
        )

        from ..expression.statements.sequence import SnowflakeNextvalExpression

        operation = operation_spelling(expr.operation)
        if operation == "SET DEFAULT":
            value = expr.new_value
            # Only a bare ``<seq_name>.NEXTVAL`` reference is a default here.
            # The node can carry an alias for its SELECT use; an alias in a
            # DEFAULT position is not part of the grammar, so it is refused
            # rather than stripped or emitted.
            if not isinstance(value, SnowflakeNextvalExpression) or value.alias is not None:
                raise UnsupportedFeatureError(
                    self.name,
                    "ALTER COLUMN SET DEFAULT",
                    suggestion=(
                        "Snowflake changes only an existing sequence default, spelled "
                        "SET DEFAULT <seq_name>.NEXTVAL. Setting a non-sequence default "
                        "requires a full column re-specification through ALTER TABLE ... "
                        "MODIFY COLUMN <col> <type> DEFAULT <value>, because the ALTER "
                        "COLUMN action does not carry the column type."
                    ),
                )
        if operation not in self._ALTER_COLUMN_ACTIONS:
            raise UnsupportedFeatureError(
                self.name,
                f"ALTER COLUMN {operation}",
                suggestion=(
                    "This ALTER COLUMN action carries Snowflake's DROP DEFAULT, "
                    "SET DEFAULT <seq_name>.NEXTVAL, SET NOT NULL, DROP NOT NULL "
                    "and [ SET DATA ] TYPE property actions. COMMENT / UNSET "
                    "COMMENT, masking and projection policies, and tags are "
                    "separate clauses with their own actions."
                ),
            )
        if expr.cascade:
            raise UnsupportedFeatureError(
                self.name,
                "ALTER COLUMN CASCADE",
                suggestion="Snowflake's ALTER COLUMN actions carry no CASCADE.",
            )
        return super().format_alter_column_action(expr)

    def format_drop_table_constraint_action(
        self, expr: DropTableConstraintAction
    ) -> Tuple[str, tuple]:
        """Format Snowflake's ``DROP`` constraint action, by name or by kind.

        The grammar has one production with two addressable forms::

            DROP {   CONSTRAINT <constraint_name>
                   | PRIMARY KEY
                   | UNIQUE | FOREIGN KEY ( <col_name> [ , ... ] ) }
                 [ CASCADE | RESTRICT ]

        **Which address applies** is not decided here: core's
        :meth:`_resolve_drop_constraint_address` makes the one decision and
        returns ``"name"`` or ``"kind"``.  A name alone resolves to ``"name"``;
        a declaration alone resolves to ``"kind"`` because this dialect
        advertises it; both resolve to ``"name"`` only when the declaration's
        name equals ``constraint_name``, and any other combination of the two
        is an **ambiguous address** refused by core.  This formatter only
        branches on that answer.

        **By name** -- ``DROP CONSTRAINT <name>``.  It is the only address a
        CHECK can use: the reference states *"For CHECK constraints, the
        constraint_name is required"*, and CHECK is not one of the kind
        alternatives.

        **By kind** -- ``DROP PRIMARY KEY`` / ``DROP UNIQUE (<cols>)`` /
        ``DROP FOREIGN KEY (<cols>)``.  The declaration is a
        :class:`TableConstraint`; its branch says which kind it is.
        ``PRIMARY KEY`` is the table's one primary key and needs no column
        list; ``UNIQUE`` and ``FOREIGN KEY`` name the local columns the
        production requires.  A declaration-only CHECK is refused by name,
        since it has no kind branch and no name here.

        The ``[ CASCADE | RESTRICT ]`` tail is one switch on this node, so only
        ``CASCADE`` is renderable; it stays appended exactly as before.  No
        branch carries ``IF EXISTS`` -- ``supports_drop_constraint_if_exists``
        answers ``False`` -- so that request is refused before formatting.

        Args:
            expr: The action carrying the name or the declaration, and the
                optional cascade flag.

        Returns:
            A ``(sql, params)`` tuple with empty parameters.

        Raises:
            ValueError: Neither ``constraint_name`` nor ``constraint`` is given
                (raised by core's resolver), or a kind form names a kind whose
                column list the grammar requires but the declaration does not
                carry.
            TypeError: ``constraint`` is not a :class:`TableConstraint` (raised
                by core's resolver).
            UnsupportedFeatureError: ``IF EXISTS`` was requested, the two
                addresses are ambiguous, or the declaration's branch has no
                kind alternative in this grammar (CHECK included).

        https://docs.snowflake.com/en/sql-reference/sql/alter-table
        """
        address = self._resolve_drop_constraint_address(expr)
        if expr.if_exists is True:
            raise UnsupportedFeatureError(
                self.name,
                "DROP CONSTRAINT IF EXISTS",
                suggestion="Snowflake does not support IF EXISTS on DROP CONSTRAINT. "
                           "Pre-check information_schema.TABLE_CONSTRAINTS.",
            )
        if address == "name":
            result = f"DROP CONSTRAINT {self.format_identifier(expr.constraint_name)}"
        else:
            result = self._format_drop_constraint_by_kind(expr.constraint)
        if expr.cascade:
            result += " CASCADE"
        return result, ()

    def _format_drop_constraint_by_kind(self, declaration) -> str:
        """Format the by-kind ``DROP`` branch, or refuse it by name.

        Called only after core's resolver answered ``"kind"``, so this method
        holds no addressing rule of its own -- only the kind formatting and the
        validation of what the kind branch requires.
        """
        if not isinstance(declaration, TableConstraint):
            raise TypeError(
                "DropTableConstraintAction.constraint must be a TableConstraint, "
                f"got {type(declaration).__name__}"
            )
        branch = declaration.branch
        if isinstance(branch, TablePrimaryKeyConstraint):
            # One primary key per table: the grammar's branch names the kind
            # alone, so no column list is formatted.
            return "DROP PRIMARY KEY"
        if isinstance(branch, TableUniqueConstraint):
            return f"DROP UNIQUE ({self._format_drop_constraint_columns(branch, 'UNIQUE')})"
        if isinstance(branch, TableForeignKeyConstraint):
            return (
                "DROP FOREIGN KEY "
                f"({self._format_drop_constraint_columns(branch, 'FOREIGN KEY')})"
            )
        if isinstance(branch, TableCheckConstraint):
            raise UnsupportedFeatureError(
                self.name,
                "DROP CONSTRAINT by kind for CHECK",
                suggestion="CHECK is not one of the kind alternatives: Snowflake requires "
                           "constraint_name for a CHECK constraint. Pass the name instead "
                           "of the declaration.",
            )
        raise UnsupportedFeatureError(
            self.name,
            f"DROP CONSTRAINT by kind for {type(branch).__name__}",
            suggestion="Snowflake addresses PRIMARY KEY, UNIQUE and FOREIGN KEY by kind; "
                       "address any other constraint by its name.",
        )

    def _format_drop_constraint_columns(self, branch, kind: str) -> str:
        """The mandatory local column list of a by-kind ``DROP``."""
        if not branch.columns:
            raise ValueError(
                f"DROP {kind} requires at least one column, but the declaration has none"
            )
        return ", ".join(self.format_identifier(column) for column in branch.columns)
