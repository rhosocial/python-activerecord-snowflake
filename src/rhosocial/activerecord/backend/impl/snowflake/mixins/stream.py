# src/rhosocial/activerecord/backend/impl/snowflake/mixins/stream.py
"""SnowflakeStreamMixin — stream (change data capture) DDL support."""

from typing import Tuple, TYPE_CHECKING
from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError
from rhosocial.activerecord.backend.expression.functions import (
    TemporalOptionsExpression,
)

if TYPE_CHECKING:
    from ..expression.statements.ddl.stream import (
        SnowflakeCreateStreamStatement,
        SnowflakeDropStreamStatement,
    )


class SnowflakeStreamMixin:
    """Mixin for Snowflake stream (CDC) support."""
    __capability_gate__ = True

    def supports_stream(self) -> bool:
        """Snowflake supports streams."""
        return True

    def validate_stream_gate(self) -> bool:
        """One check: this dialect renders the feature. Returns True or raises."""
        if not self.supports_stream():
            raise UnsupportedFeatureError(self.name, 'STREAM')
        return True

    def format_create_stream_statement(
        self, expr: "SnowflakeCreateStreamStatement"
    ) -> Tuple[str, tuple]:
        """Format CREATE [OR REPLACE] STREAM statement.

        Args:
            expr: :class:`SnowflakeCreateStreamStatement`.

        Returns:
            Tuple of (SQL string, empty params tuple).

        Raises:
            ValueError: when ``object_name`` is not specified.
        """
        self.validate_stream_gate()
        if expr.object_name is None:
            raise ValueError("CREATE STREAM requires an object_name")
        parts = ["CREATE"]
        if expr.or_replace:
            parts.append("OR REPLACE")
        parts.append("STREAM")
        if expr.if_not_exists:
            parts.append("IF NOT EXISTS")
        parts.append(self.format_identifier(expr.name))
        parts.append("ON")
        parts.append(expr.object_type.value)
        parts.append(self.format_identifier(expr.object_name))
        if expr.append_only is not None:
            parts.append(
                f"APPEND_ONLY = {str(bool(expr.append_only)).upper()}"
            )
        if expr.insert_only is not None:
            parts.append(
                f"INSERT_ONLY = {str(bool(expr.insert_only)).upper()}"
            )
        if expr.show_initial_rows is not None:
            parts.append(
                f"SHOW_INITIAL_ROWS = {str(bool(expr.show_initial_rows)).upper()}"
            )
        # AT / BEFORE is a clause, not part of the name, so it formats through
        # the node a time-travelled FROM reference uses.
        if expr.at is not None:
            clause, _ = self.format_temporal_options_expression(
                TemporalOptionsExpression(expr.dialect, {"AT": expr.at})
            )
            parts.append(clause)
        if expr.before is not None:
            clause, _ = self.format_temporal_options_expression(
                TemporalOptionsExpression(expr.dialect, {"BEFORE": expr.before})
            )
            parts.append(clause)
        if expr.copy_grants is not None:
            parts.append(f"COPY_GRANTS = {str(bool(expr.copy_grants)).upper()}")
        if expr.comment is not None:
            parts.append(
                f"COMMENT = '{self.escape_sql_string(expr.comment)}'"
            )
        return " ".join(parts), ()

    def format_drop_stream_statement(
        self, expr: "SnowflakeDropStreamStatement"
    ) -> Tuple[str, tuple]:
        """Format DROP STREAM statement.

        Args:
            expr: :class:`SnowflakeDropStreamStatement`.

        Returns:
            Tuple of (SQL string, empty params tuple).

        """
        self.validate_stream_gate()
        parts = ["DROP STREAM"]
        if expr.if_exists:
            parts.append("IF EXISTS")
        parts.append(self.format_identifier(expr.name))
        return " ".join(parts), ()
