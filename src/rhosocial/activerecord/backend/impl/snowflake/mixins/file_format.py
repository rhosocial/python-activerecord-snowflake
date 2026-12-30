# src/rhosocial/activerecord/backend/impl/snowflake/mixins/file_format.py
"""SnowflakeFileFormatMixin — file format DDL support."""

from enum import Enum
from typing import Any, Tuple, TYPE_CHECKING
from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError

if TYPE_CHECKING:
    from ..expression.statements.ddl.file_format import (
        SnowflakeAlterFileFormatStatement,
        SnowflakeCreateFileFormatStatement,
        SnowflakeDropFileFormatStatement,
    )


def _format_ff_value(value: Any, escape: callable) -> str:
    """Format a single format option value.

    Strings are quoted, booleans uppercased, lists/tuples formatted as
    parenthesized lists and numbers left verbatim.
    """
    if isinstance(value, bool):
        return str(value).upper()
    if isinstance(value, (list, tuple)):
        inner = ", ".join(_format_ff_value(v, escape) for v in value)
        return f"({inner})"
    if isinstance(value, str):
        return f"'{escape(value)}'"
    return str(value)


class SnowflakeFileFormatMixin:
    """Mixin for Snowflake file format support."""
    __capability_group__ = "file_formats"
    __capability_gate__ = True

    def supports_file_formats(self) -> bool:
        """Snowflake supports named file formats."""
        return True

    def validate_file_formats_gate(self) -> bool:
        """One check: this dialect formats the feature. Returns True or raises."""
        if not self.supports_file_formats():
            raise UnsupportedFeatureError(self.name, 'FILE FORMAT')
        return True

    def format_create_file_format_statement(
        self, expr: "SnowflakeCreateFileFormatStatement"
    ) -> Tuple[str, tuple]:
        """Format CREATE [OR REPLACE] FILE FORMAT statement.

        Args:
            expr: :class:`SnowflakeCreateFileFormatStatement`.

        Returns:
            Tuple of (SQL string, empty params tuple).

        """
        self.validate_file_formats_gate()
        parts = ["CREATE"]
        if expr.or_replace:
            parts.append("OR REPLACE")
        parts.append("FILE FORMAT")
        if expr.if_not_exists:
            parts.append("IF NOT EXISTS")
        parts.append(self.format_identifier(expr.name))
        if expr.type_ is not None:
            # The declared type of ``type_`` admits the enum and the raw
            # string; the enum's own value is the spelling, read off the
            # member by name once the kind is known rather than probed for.
            type_value = expr.type_.value if isinstance(expr.type_, Enum) else expr.type_
            parts.append(f"TYPE = {str(type_value).upper()}")
        for key, value in expr.options.items():
            parts.append(
                f"{key} = {_format_ff_value(value, self.escape_sql_string)}"
            )
        if expr.comment is not None:
            parts.append(
                f"COMMENT = '{self.escape_sql_string(expr.comment)}'"
            )
        return " ".join(parts), ()

    def format_alter_file_format_statement(
        self, expr: "SnowflakeAlterFileFormatStatement"
    ) -> Tuple[str, tuple]:
        """Format ALTER FILE FORMAT SET statement.

        Args:
            expr: :class:`SnowflakeAlterFileFormatStatement`.

        Returns:
            Tuple of (SQL string, empty params tuple).

        Raises:
            ValueError: when no ``SET`` property is specified.
        """
        self.validate_file_formats_gate()
        options: list[str] = []
        for key, value in expr.options.items():
            options.append(
                f"{key} = {_format_ff_value(value, self.escape_sql_string)}"
            )
        if expr.comment is not None:
            options.append(
                f"COMMENT = '{self.escape_sql_string(expr.comment)}'"
            )
        if not options:
            raise ValueError("ALTER FILE FORMAT SET requires a property")
        parts = ["ALTER FILE FORMAT"]
        if expr.if_exists:
            parts.append("IF EXISTS")
        parts.append(self.format_identifier(expr.name))
        parts.append("SET")
        parts.extend(options)
        return " ".join(parts), ()

    def format_drop_file_format_statement(
        self, expr: "SnowflakeDropFileFormatStatement"
    ) -> Tuple[str, tuple]:
        """Format DROP FILE FORMAT statement.

        Args:
            expr: :class:`SnowflakeDropFileFormatStatement`.

        Returns:
            Tuple of (SQL string, empty params tuple).

        """
        self.validate_file_formats_gate()
        parts = ["DROP FILE FORMAT"]
        if expr.if_exists:
            parts.append("IF EXISTS")
        parts.append(self.format_identifier(expr.name))
        return " ".join(parts), ()
