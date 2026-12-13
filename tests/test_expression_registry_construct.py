# tests/test_expression_registry_construct.py
"""Construct-level checks for Snowflake's published expression table.

No database and no emulator: the registry is data, and a value's route into
SQL is a dialect call. What is asserted here is exactly what this backend must
publish, and how a value at a value position reaches SQL.
"""

from rhosocial.activerecord.backend.expression.bases.coerce import value_expression
from rhosocial.activerecord.backend.expression.functions.function_call import FunctionCall
from rhosocial.activerecord.backend.expression.value_types.parameter import Parameter
from rhosocial.activerecord.backend.impl.snowflake.dialect import SnowflakeDialect


def test_parameter_binds_by_default_and_inlines_only_when_asked() -> None:
    dialect = SnowflakeDialect()

    sql, params = Parameter(dialect, "O'Neil").to_sql()
    assert sql == "%s"
    assert params == ("O'Neil",)

    sql, params = Parameter(dialect, "O'Neil", inline=True).to_sql()
    assert params == ()
    assert "%s" not in sql
    assert "O''Neil" in sql


def test_raw_value_at_value_position_is_bound_not_interpolated() -> None:
    dialect = SnowflakeDialect()

    sql, params = value_expression(dialect, "secret").to_sql()
    assert sql == "%s"
    assert params == ("secret",)
    assert "secret" not in sql

    sql, params = FunctionCall(dialect, "lower", "secret").to_sql()
    assert "secret" not in sql
    assert "%s" in sql
    assert params == ("secret",)
