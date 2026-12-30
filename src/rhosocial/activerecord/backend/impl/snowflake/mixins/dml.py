# src/rhosocial/activerecord/backend/impl/snowflake/mixins/dml.py
"""SnowflakeDMLMixin — Snowflake DML statement support (INSERT OVERWRITE)."""

from typing import Tuple, TYPE_CHECKING

from ..expression.statements.dml import SnowflakeInsertExpression

if TYPE_CHECKING:
    from rhosocial.activerecord.backend.expression.statements import (
        InsertStatement,
    )


class SnowflakeDMLMixin:
    """Mixin for Snowflake DML statement support.

    Adds ``INSERT OVERWRITE`` on top of the core ``DMLMixin``. The Snowflake
    ``SnowflakeInsertExpression`` carries the ``overwrite`` flag as a typed
    field so no core changes are required.
    """
    # Container: a statement / type aggregation, not one capability question.
    __capability_kind__ = "container"

    def supports_insert_overwrite(self) -> bool:
        """Snowflake supports the INSERT OVERWRITE statement."""
        return True

    def format_insert_statement(
        self, expr: "InsertStatement"
    ) -> Tuple[str, tuple]:
        """Format an INSERT statement, honouring the ``overwrite`` option.

        When the statement is a :class:`SnowflakeInsertExpression` whose
        ``overwrite`` field is truthy it is formatted as
        ``INSERT OVERWRITE INTO ...``; any other INSERT keeps the core
        formatting. Snowflake's ``INSERT OVERWRITE`` truncates the target table
        inside the same transaction (avoiding the implicit commit of a separate
        TRUNCATE). The flag belongs to the Snowflake expression alone -- the
        core ``InsertStatement`` declares no such field -- so the subclass is
        asked by name rather than probed for the attribute.

        The overwrite spelling changes the verb of the statement the core
        formatter produced and nothing else: the INTO target, the columns, the
        source and any RETURNING clause stay exactly as core formatted them.

        Args:
            expr: :class:`InsertStatement`.

        Returns:
            Tuple of (SQL string, params tuple).
        """
        sql, params = super().format_insert_statement(expr)
        if isinstance(expr, SnowflakeInsertExpression) and expr.overwrite:
            sql = "INSERT OVERWRITE" + sql[len("INSERT"):]
        return sql, params
