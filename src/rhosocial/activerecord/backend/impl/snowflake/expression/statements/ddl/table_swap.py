# src/rhosocial/activerecord/backend/impl/snowflake/expression/statements/ddl/table_swap.py
"""Snowflake ``ALTER TABLE ... SWAP WITH`` expression.

Snowflake swaps the names of two existing tables in a single transaction::

    ALTER TABLE <name> SWAP WITH <target_table_name>

The old table's data is left under the other table's name after the swap, so
the caller decides whether that name becomes the backup or is dropped.  The
statement is formatted by ``SnowflakeTableModifierMixin.format_swap_table_statement``.

Evidence: https://docs.snowflake.com/en/sql-reference/sql/alter-table
"""

from typing import TYPE_CHECKING

from rhosocial.activerecord.backend.expression.bases.bases import BaseExpression
from rhosocial.activerecord.backend.expression.objects import Table

if TYPE_CHECKING:  # pragma: no cover
    from rhosocial.activerecord.backend.dialect import SQLDialectBase

__all__ = ["SnowflakeSwapTableStatement"]


class SnowflakeSwapTableStatement(BaseExpression):
    """One ``ALTER TABLE <table> SWAP WITH <other_table>`` statement."""

    def __init__(
        self,
        dialect: "SQLDialectBase",
        table: Table,
        other_table: Table,
    ) -> None:
        super().__init__(dialect)
        self.table = table
        self.other_table = other_table

    @property
    def format_method(self) -> str:
        """The dialect formatting method that formats this statement."""
        return "format_swap_table_statement"
