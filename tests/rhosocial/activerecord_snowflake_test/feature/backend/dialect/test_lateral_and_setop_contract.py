# tests/rhosocial/activerecord_snowflake_test/feature/backend/dialect/test_lateral_and_setop_contract.py
"""Snowflake: the lateral probe lives in the join domain, and clauses are gated.

``supports_lateral_join`` used to sit in the catch-all capability mixin beside
CTE, window, MERGE and EXPLAIN answers. It now lives in its own lateral-join
mixin (with the gate beside it), is wired before core's ``LateralJoinMixin`` so
the local answer wins, and the shared formatter renders the source as
``LATERAL (...) AS alias`` with the join carried by the join clause.

The set-operation half pins the single spelling hook both node shapes call, the
result-level ORDER BY / LIMIT Snowflake advertises, and the locking clause it
does not have.
"""
import pytest

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError
from rhosocial.activerecord.backend.expression import (
    Column,
    ForUpdateClause,
    LimitOffsetClause,
    OrderByClause,
    QueryStatement,
    SetOperationStatement,
    Subquery,
)
from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.expression.query_parts import JoinClause, JoinType
from rhosocial.activerecord.backend.expression.sources import NamedRelationRef
from rhosocial.activerecord.backend.expression.sources.query_sources import (
    LateralExpression,
    SetOperation,
)
from rhosocial.activerecord.backend.impl.snowflake.dialect import SnowflakeDialect
from rhosocial.activerecord.backend.impl.snowflake.mixins.capabilities import (
    SnowflakeCapabilityMixin,
)
from rhosocial.activerecord.backend.impl.snowflake.mixins.lateral_join import (
    SnowflakeLateralJoinMixin,
)


@pytest.fixture
def dialect() -> SnowflakeDialect:
    return SnowflakeDialect()


def test_the_lateral_probe_lives_in_its_own_domain():
    assert "supports_lateral_join" in SnowflakeLateralJoinMixin.__dict__
    assert "supports_lateral_join" not in SnowflakeCapabilityMixin.__dict__
    assert SnowflakeLateralJoinMixin.__capability_group__ == "lateral_join"


def test_the_local_probe_wins_over_the_shared_default(dialect):
    """Core's ``LateralJoinMixin`` answers False; the local answer must be read."""
    assert dialect.supports_lateral_join() is True
    assert type(dialect).supports_lateral_join is SnowflakeLateralJoinMixin.supports_lateral_join


def test_lateral_renders_as_a_plain_source(dialect):
    lateral = LateralExpression(
        dialect, Subquery(dialect, "SELECT item_id FROM order_items"), alias="items"
    )

    sql, params = lateral.to_sql()

    assert sql == 'LATERAL (SELECT item_id FROM order_items) AS "items"'
    assert params == ()


def test_lateral_joined_with_cross_join(dialect):
    lateral = LateralExpression(
        dialect, Subquery(dialect, "SELECT item_id FROM order_items"), alias="items"
    )
    join = JoinClause(
        dialect,
        left_table=NamedRelationRef(dialect, Table(dialect, "orders")),
        right_table=lateral,
        join_type=JoinType.CROSS,
    )

    sql, params = join.to_sql()

    assert sql == (
        '"orders" CROSS JOIN LATERAL '
        '(SELECT item_id FROM order_items) AS "items"'
    )
    assert params == ()


def test_lateral_sole_from_source_is_refused(dialect):
    lateral = LateralExpression(dialect, Subquery(dialect, "SELECT 1"), alias="w")
    query = QueryStatement(dialect, select=[Column(dialect, "id")], from_=lateral)

    with pytest.raises(ValueError, match="LATERAL"):
        query.to_sql()


def test_the_gate_refuses_when_the_probe_is_off(dialect, monkeypatch):
    monkeypatch.setattr(dialect, "supports_lateral_join", lambda: False)
    lateral = LateralExpression(dialect, Subquery(dialect, "SELECT 1"), alias="w")

    with pytest.raises(UnsupportedFeatureError, match="LATERAL"):
        lateral.to_sql()


def _arm(dialect, table="a", **clauses):
    return QueryStatement(dialect, select=[Column(dialect, "id")], from_=table, **clauses)


@pytest.mark.parametrize(
    "op, expected",
    [
        ("union", "UNION"),
        ("union_all", "UNION ALL"),
        ("intersect", "INTERSECT"),
        ("except", "EXCEPT"),
    ],
)
def test_both_node_shapes_share_one_spelling(dialect, op, expected):
    left = _arm(dialect, "a")
    right = _arm(dialect, "b")

    binary_sql, _ = SetOperation(dialect, op=op, left=left, right=right).to_sql()
    statement_sql, _ = SetOperationStatement(dialect, op=op, parts=[left, right]).to_sql()

    assert f" {expected} " in binary_sql
    assert statement_sql == binary_sql


def test_for_update_on_a_compound_is_refused(dialect):
    left = _arm(dialect, "a", for_update=ForUpdateClause(dialect))
    right = _arm(dialect, "b")

    assert dialect.supports_set_operation_for_update() is False
    with pytest.raises(ValueError, match=r"arm 0.*FOR UPDATE"):
        SetOperationStatement(dialect, op="union_all", parts=[left, right]).to_sql()


def test_trailing_order_by_and_limit_follow_the_compound(dialect):
    node = SetOperationStatement(
        dialect,
        op="union_all",
        parts=[_arm(dialect, "a"), _arm(dialect, "b")],
        order_by=OrderByClause(dialect, [(Column(dialect, "id"), "DESC")]),
        limit_offset=LimitOffsetClause(dialect, limit=5),
    )

    sql, params = node.to_sql()

    assert 'ORDER BY "id" DESC' in sql
    assert sql.endswith("LIMIT %s")
    assert params == (5,)


def test_arm_order_by_is_refused_with_the_arm_named(dialect):
    left = _arm(dialect, "a", order_by=OrderByClause(dialect, [Column(dialect, "id")]))
    right = _arm(dialect, "b")

    with pytest.raises(ValueError, match=r"arm 0.*ORDER BY"):
        SetOperationStatement(dialect, op="union_all", parts=[left, right]).to_sql()


def test_parenthesized_arms_are_not_advertised(dialect):
    assert dialect.supports_set_operation_parenthesized_arms() is False
