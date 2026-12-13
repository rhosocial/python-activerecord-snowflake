# src/rhosocial/activerecord/backend/impl/snowflake/mixins/pipe.py
"""SnowflakePipeMixin — pipe (Snowpipe) DDL support."""

from typing import Tuple, TYPE_CHECKING

from ..expression.statements.ddl.pipe import SnowflakeAlterPipeMode
from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError

if TYPE_CHECKING:
    from ..expression.statements.ddl.pipe import (
        SnowflakeAlterPipeStatement,
        SnowflakeCreatePipeStatement,
        SnowflakeDropPipeStatement,
    )


class SnowflakePipeMixin:
    """Mixin for Snowflake pipe (Snowpipe) support."""
    __capability_group__ = "pipes"
    __capability_gate__ = True

    def supports_pipes(self) -> bool:
        """Snowflake supports pipes."""
        return True

    def validate_pipes_gate(self) -> bool:
        """One check: this dialect renders the feature. Returns True or raises."""
        if not self.supports_pipes():
            raise UnsupportedFeatureError(self.name, 'PIPE')
        return True

    def format_create_pipe_statement(
        self, expr: "SnowflakeCreatePipeStatement"
    ) -> Tuple[str, tuple]:
        """Format CREATE [OR REPLACE] PIPE statement.

        Args:
            expr: :class:`SnowflakeCreatePipeStatement`.

        Returns:
            Tuple of (SQL string, empty params tuple).

        Raises:
            ValueError: when ``copy_sql`` is not specified.
        """
        self.validate_pipes_gate()
        if expr.copy_sql is None:
            raise ValueError("CREATE PIPE requires a copy_sql body")
        parts = ["CREATE"]
        if expr.or_replace:
            parts.append("OR REPLACE")
        parts.append("PIPE")
        if expr.if_not_exists:
            parts.append("IF NOT EXISTS")
        parts.append(self.format_identifier(expr.name))
        if expr.auto_ingest is not None:
            parts.append(f"AUTO_INGEST = {str(bool(expr.auto_ingest)).upper()}")
        if expr.error_integration is not None:
            parts.append(
                f"ERROR_INTEGRATION = "
                f"{self.format_identifier(expr.error_integration)}"
            )
        if expr.aws_sns_topic is not None:
            parts.append(
                f"AWS_SNS_TOPIC = '{self.escape_sql_string(expr.aws_sns_topic)}'"
            )
        if expr.integration is not None:
            parts.append(
                f"INTEGRATION = '{self.escape_sql_string(expr.integration)}'"
            )
        if expr.comment is not None:
            parts.append(
                f"COMMENT = '{self.escape_sql_string(expr.comment)}'"
            )
        parts.extend(["AS", str(expr.copy_sql)])
        return " ".join(parts), ()

    def format_alter_pipe_statement(
        self, expr: "SnowflakeAlterPipeStatement"
    ) -> Tuple[str, tuple]:
        """Format ALTER PIPE statement.

        Emits ``REFRESH`` / ``SET ...`` / pause / resume based on
        :attr:`expr.mode`.

        Args:
            expr: :class:`SnowflakeAlterPipeStatement`.

        Returns:
            Tuple of (SQL string, empty params tuple).

        Raises:
            ValueError: SET with no property.
        """
        self.validate_pipes_gate()
        parts = ["ALTER PIPE"]
        if expr.if_exists:
            parts.append("IF EXISTS")
        parts.append(self.format_identifier(expr.name))
        mode = expr.mode
        if mode is SnowflakeAlterPipeMode.REFRESH:
            parts.append("REFRESH")
            if expr.modified_after is not None:
                value = self.escape_sql_string(str(expr.modified_after))
                parts.append(f"MODIFIED_AFTER => '{value}'")
            return " ".join(parts), ()
        if mode is SnowflakeAlterPipeMode.PAUSE:
            parts.append("SET PIPE_EXECUTION_PAUSED = TRUE")
            return " ".join(parts), ()
        if mode is SnowflakeAlterPipeMode.RESUME:
            parts.append("SET PIPE_EXECUTION_PAUSED = FALSE")
            return " ".join(parts), ()
        options = []
        if expr.pipe_execution_paused is not None:
            options.append(
                "PIPE_EXECUTION_PAUSED = "
                f"{str(bool(expr.pipe_execution_paused)).upper()}"
            )
        if expr.comment is not None:
            options.append(
                f"COMMENT = '{self.escape_sql_string(expr.comment)}'"
            )
        if not options:
            raise ValueError("ALTER PIPE SET requires at least one property")
        parts.append("SET")
        parts.extend(options)
        return " ".join(parts), ()

    def format_drop_pipe_statement(
        self, expr: "SnowflakeDropPipeStatement"
    ) -> Tuple[str, tuple]:
        """Format DROP PIPE statement.

        Args:
            expr: :class:`SnowflakeDropPipeStatement`.

        Returns:
            Tuple of (SQL string, empty params tuple).

        """
        self.validate_pipes_gate()
        parts = ["DROP PIPE"]
        if expr.if_exists:
            parts.append("IF EXISTS")
        parts.append(self.format_identifier(expr.name))
        return " ".join(parts), ()
