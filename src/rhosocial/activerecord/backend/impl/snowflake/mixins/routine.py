# src/rhosocial/activerecord/backend/impl/snowflake/mixins/routine.py
"""SnowflakeRoutineMixin — procedure / function DDL support."""

from typing import Tuple, TYPE_CHECKING

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError

from ..suggestion.function_suggestion import SnowflakeFunctionSuggestionMixin

if TYPE_CHECKING:
    from ..expression.statements.ddl.routine import (
        SnowflakeCreateFunctionStatement,
        SnowflakeCreateProcedureStatement,
        SnowflakeDropRoutineStatement,
    )


class SnowflakeRoutineMixin(SnowflakeFunctionSuggestionMixin):
    """Mixin for Snowflake stored procedure / UDF support.

    The function-catalogue answer is inherited from the suggestion package;
    what stays here is the capability gate and the three routine formatters.
    """
    __capability_group__ = "routines"
    __capability_gate__ = True

    def supports_routines(self) -> bool:
        """Snowflake supports procedures and functions."""
        return True

    def validate_routines_gate(self) -> bool:
        """One check: this dialect renders the feature. Returns True or raises."""
        if not self.supports_routines():
            raise UnsupportedFeatureError(self.name, 'ROUTINE')
        return True

    def format_create_procedure_statement(
        self, expr: "SnowflakeCreateProcedureStatement"
    ) -> Tuple[str, tuple]:
        """Format CREATE [OR REPLACE] PROCEDURE statement.

        Args:
            expr: :class:`SnowflakeCreateProcedureStatement`.

        Returns:
            Tuple of (SQL string, empty params tuple).

        """
        self.validate_routines_gate()
        parts = ["CREATE"]
        if expr.or_replace:
            parts.append("OR REPLACE")
        parts.append("PROCEDURE")
        parts.append(self.format_identifier(expr.name))
        from rhosocial.activerecord.backend.expression.types import DataType

        if not expr.args:
            parts.append("()")
        else:
            rendered = []
            for arg in expr.args:
                arg_name, arg_type = arg
                if arg_type is not None:
                    arg_type, _ = DataType.as_type(self, arg_type).to_sql()
                arg_type_sql = arg_type
                if arg_name:
                    rendered.append(
                        f"{self.format_identifier(arg_name)} {arg_type_sql}"
                    )
                else:
                    rendered.append(arg_type_sql)
            parts.append("(" + ", ".join(rendered) + ")")
        returns = expr.returns
        if returns is not None:
            returns, _ = DataType.as_type(self, returns).to_sql()
        parts.append(f"RETURNS {returns}")
        parts.append(f"LANGUAGE {expr.language.value}")
        if expr.execute_as is not None:
            parts.append(f"EXECUTE AS {expr.execute_as.value}")
        if expr.body is not None:
            parts.append(f"AS $$ {expr.body} $$")
        if expr.comment is not None:
            parts.append(
                f"COMMENT = '{self.escape_sql_string(expr.comment)}'"
            )
        return " ".join(parts), ()

    def format_create_function_statement(
        self, expr: "SnowflakeCreateFunctionStatement"
    ) -> Tuple[str, tuple]:
        """Format CREATE [OR REPLACE] FUNCTION statement.

        Args:
            expr: :class:`SnowflakeCreateFunctionStatement`.

        Returns:
            Tuple of (SQL string, empty params tuple).

        """
        self.validate_routines_gate()
        parts = ["CREATE"]
        if expr.or_replace:
            parts.append("OR REPLACE")
        parts.append("FUNCTION")
        parts.append(self.format_identifier(expr.name))
        from rhosocial.activerecord.backend.expression.types import DataType

        if not expr.args:
            parts.append("()")
        else:
            rendered = []
            for arg in expr.args:
                arg_name, arg_type = arg
                if arg_type is not None:
                    arg_type, _ = DataType.as_type(self, arg_type).to_sql()
                arg_type_sql = arg_type
                if arg_name:
                    rendered.append(
                        f"{self.format_identifier(arg_name)} {arg_type_sql}"
                    )
                else:
                    rendered.append(arg_type_sql)
            parts.append("(" + ", ".join(rendered) + ")")
        returns = expr.returns
        if returns is not None:
            returns, _ = DataType.as_type(self, returns).to_sql()
        parts.append(f"RETURNS {returns}")
        parts.append(f"LANGUAGE {expr.language.value}")
        if expr.immutable:
            parts.append("IMMUTABLE")
        elif expr.volatile:
            parts.append("VOLATILE")
        if expr.execute_as is not None:
            parts.append(f"EXECUTE AS {expr.execute_as.value}")
        if expr.body is not None:
            parts.append(f"AS $$ {expr.body} $$")
        if expr.comment is not None:
            parts.append(
                f"COMMENT = '{self.escape_sql_string(expr.comment)}'"
            )
        return " ".join(parts), ()

    def format_drop_routine_statement(
        self, expr: "SnowflakeDropRoutineStatement"
    ) -> Tuple[str, tuple]:
        """Format DROP PROCEDURE / FUNCTION statement.

        Args:
            expr: :class:`SnowflakeDropRoutineStatement`.

        Returns:
            Tuple of (SQL string, empty params tuple).

        """
        self.validate_routines_gate()
        parts = [f"DROP {expr.routine_type.value}"]
        if expr.if_exists:
            parts.append("IF EXISTS")
        parts.append(self.format_identifier(expr.name))
        return " ".join(parts), ()
