# tests/rhosocial/activerecord_snowflake_test/feature/backend/construct/dialect/test_order_by_nulls.py
from rhosocial.activerecord.backend.expression import Column, OrderByItem
from rhosocial.activerecord.backend.expression.query_parts.query_parts import NullsOrder, SortDirection
from rhosocial.activerecord.backend.impl.snowflake.dialect import SnowflakeDialect


def test_snowflake_nulls_ordering_capability_and_default():
    d = SnowflakeDialect()
    assert d.supports_nulls_first_last() is True
    assert d.default_nulls_order(SortDirection.ASC) == NullsOrder.LAST
    assert d.default_nulls_order(SortDirection.DESC) == NullsOrder.FIRST


def test_snowflake_renders_nulls_first_last():
    d = SnowflakeDialect()
    sql, _ = OrderByItem(d, Column(d, "id"), "asc", "first").to_sql()
    assert "NULLS FIRST" in sql.upper()
    sql, _ = OrderByItem(d, Column(d, "id"), "asc", "last").to_sql()
    assert "NULLS LAST" in sql.upper()
