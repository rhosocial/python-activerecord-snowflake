# tests/test_expression_registry_construct.py
"""Construct-level checks for Snowflake's published expression table.

No database and no emulator: the registry is data, and a value's route into
SQL is a dialect call. What is asserted here is exactly what this backend must
publish, and how a value at a value position reaches SQL.
"""

from rhosocial.activerecord.backend.expression.coerce import value_expression
from rhosocial.activerecord.backend.expression.core import FunctionCall, Parameter
from rhosocial.activerecord.backend.expression_registry import CORE_EXPRESSIONS
from rhosocial.activerecord.backend.impl.dummy.expression_registry import DUMMY_EXPRESSIONS
from rhosocial.activerecord.backend.impl.snowflake.dialect import SnowflakeDialect
from rhosocial.activerecord.backend.impl.snowflake.expression.wildcard import (
    SnowflakeAllColumnsWildcard,
)
from rhosocial.activerecord.backend.impl.snowflake.expression_registry import (
    SNOWFLAKE_EXPRESSIONS,
    SNOWFLAKE_EXPRESSION_REGISTRY,
)
from rhosocial.activerecord.backend.impl.sqlite.expression_registry import SQLITE_EXPRESSIONS


def test_registry_is_frozen_and_exactly_core_plus_snowflake() -> None:
    assert SNOWFLAKE_EXPRESSION_REGISTRY.is_frozen
    assert set(SNOWFLAKE_EXPRESSION_REGISTRY.node_kinds()) == (
        set(CORE_EXPRESSIONS) | set(SNOWFLAKE_EXPRESSIONS)
    )


def test_registry_admits_no_sibling_backend_only_kind() -> None:
    sibling_only = (set(SQLITE_EXPRESSIONS) | set(DUMMY_EXPRESSIONS)) - set(CORE_EXPRESSIONS)
    assert sibling_only, "guard: expected at least one sibling-backend-only kind"
    assert not sibling_only.intersection(SNOWFLAKE_EXPRESSION_REGISTRY.node_kinds())


def test_parameter_kind_is_cores_and_snowflake_kind_resolves_to_its_class() -> None:
    assert SNOWFLAKE_EXPRESSION_REGISTRY.resolve_node("parameter") is Parameter

    kind = "snowflake_all_columns_wildcard"
    assert kind in SNOWFLAKE_EXPRESSIONS
    assert SNOWFLAKE_EXPRESSION_REGISTRY.resolve_node(kind) is SnowflakeAllColumnsWildcard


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
