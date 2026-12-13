# src/rhosocial/activerecord/backend/impl/snowflake/mixins/undrop.py
"""SnowflakeUndropMixin — UNDROP support."""

from typing import Tuple, TYPE_CHECKING
from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError

if TYPE_CHECKING:
    from ..expression.statements.ddl.undrop import SnowflakeUndropStatement


class SnowflakeUndropMixin:
    """Mixin for Snowflake UNDROP (object restore) support."""
    __capability_gate__ = True

    def supports_undrop(self) -> bool:
        """Snowflake supports UNDROP."""
        return True

    def validate_undrop_gate(self) -> bool:
        """One check: this dialect renders the feature. Returns True or raises."""
        if not self.supports_undrop():
            raise UnsupportedFeatureError(self.name, 'UNDROP')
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
        self.validate_undrop_gate()
        return (
            f"UNDROP {expr.object_type.value} "
            f"{self.format_identifier(expr.name)}"
        ), ()
