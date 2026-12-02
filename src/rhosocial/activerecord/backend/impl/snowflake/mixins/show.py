# src/rhosocial/activerecord/backend/impl/snowflake/mixins/show.py
"""SnowflakeShowMixin — SHOW statement support."""

from typing import Tuple, TYPE_CHECKING
from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError

if TYPE_CHECKING:
    from ..expression.introspection.show import SnowflakeShowStatement


class SnowflakeShowMixin:
    """Mixin for Snowflake SHOW statement support."""
    __capability_gate__ = True

    def supports_show(self) -> bool:
        """Snowflake supports the SHOW command."""
        return True

    def validate_show_gate(self) -> bool:
        """One check: this dialect renders the feature. Returns True or raises."""
        if not self.supports_show():
            raise UnsupportedFeatureError(self.name, 'SHOW')
        return True

    def format_show_statement(
        self, expr: "SnowflakeShowStatement"
    ) -> Tuple[str, tuple]:
        """Format a SHOW statement.

        Emits ``SHOW {type} [LIKE 'pattern'] [IN {ACCOUNT|DATABASE|SCHEMA}
        [name]] [LIMIT n]`` (clause order follows the Snowflake docs).

        Args:
            expr: :class:`SnowflakeShowStatement`.

        Returns:
            Tuple of (SQL string, empty params tuple).

        """
        self.validate_show_gate()
        parts = ["SHOW", expr.object_type.value]
        if expr.like is not None:
            parts.append(f"LIKE '{self.escape_sql_string(expr.like)}'")
        if expr.in_scope is not None:
            clause = f"IN {expr.in_scope.value}"
            if expr.in_name:
                clause += f" {self.format_identifier(expr.in_name)}"
            parts.append(clause)
        if expr.limit is not None:
            parts.append(f"LIMIT {int(expr.limit)}")
        return " ".join(parts), ()
