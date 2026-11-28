# src/rhosocial/activerecord/backend/impl/snowflake/mixins/undrop.py
"""SnowflakeUndropMixin — UNDROP support."""

from typing import Tuple, TYPE_CHECKING

if TYPE_CHECKING:
    from ..expression.statements.ddl.undrop import SnowflakeUndropStatement


class SnowflakeUndropMixin:
    """Mixin for Snowflake UNDROP (object restore) support."""

    def supports_undrop(self) -> bool:
        """Snowflake supports UNDROP."""
        return True

    def format_undrop_statement(
        self, expr: "SnowflakeUndropStatement"
    ) -> Tuple[str, tuple]:
        """Format UNDROP statement.

        Args:
            expr: :class:`SnowflakeUndropStatement`.

        Returns:
            Tuple of (SQL string, empty params tuple).

        """
        return (
            f"UNDROP {expr.object_type.value} "
            f"{self.format_identifier(expr.name)}"
        ), ()
