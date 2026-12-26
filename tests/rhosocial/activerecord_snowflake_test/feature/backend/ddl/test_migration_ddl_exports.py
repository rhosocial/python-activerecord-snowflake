# tests/rhosocial/activerecord_snowflake_test/feature/backend/ddl/test_migration_ddl_exports.py
"""Migration-facing DDL exports for Snowflake-specific schema statements.

These tests pin that migration-relevant Snowflake DDL statements are exposed
from the backend's own ``expression.ddl`` namespace and remain constructible.
"""

import pytest

from rhosocial.activerecord.backend.expression.objects import Table, Type
from rhosocial.activerecord.backend.impl.snowflake.dialect import SnowflakeDialect
from rhosocial.activerecord.backend.impl.snowflake.expression.ddl import (
    SnowflakeAlterTypeExpression,
    SnowflakeCreateTypeExpression,
    SnowflakeDropTypeExpression,
    SnowflakeObjectTypeDefinition,
    SnowflakeScalarTypeDefinition,
    SnowflakeSetTypeCommentAction,
    SnowflakeSwapTableStatement,
    SnowflakeTypeField,
    SnowflakeUnsetTypeCommentAction,
)
from rhosocial.activerecord.backend.impl.snowflake.expression.types.types import (
    SnowflakeNumberType,
    SnowflakeVarcharType,
)


def _dialect(version=(10, 8, 0)):
    return SnowflakeDialect(version=version)


def test_swap_table_statement_constructs_and_renders_from_ddl_surface():
    dialect = _dialect()
    expr = SnowflakeSwapTableStatement(
        dialect,
        Table(dialect, "orders", schema_name="public", catalog_name="db"),
        Table(dialect, "orders__stg", schema_name="public", catalog_name="db"),
    )

    assert expr.to_sql() == (
        'ALTER TABLE "db"."public"."orders" SWAP WITH "db"."public"."orders__stg"',
        (),
    )


def test_type_ddl_statements_construct_and_render_from_ddl_surface():
    dialect = _dialect()
    definition = SnowflakeScalarTypeDefinition(
        dialect,
        SnowflakeNumberType(dialect, precision=3, scale=0),
    )

    create_sql, create_params = SnowflakeCreateTypeExpression(
        dialect,
        Type(dialect, "age", schema_name="app", catalog_name="db"),
        definition,
        or_replace=True,
        comment="owner's type",
    ).to_sql()
    assert create_sql == (
        'CREATE OR REPLACE TYPE "db"."app"."age" AS NUMBER(3, 0) COMMENT = \'owner\'\'s type\''
    )
    assert create_params == ()

    alter_sql, alter_params = SnowflakeAlterTypeExpression(
        dialect,
        Type(dialect, "age", schema_name="app", catalog_name="db"),
        SnowflakeSetTypeCommentAction(dialect, "new comment"),
        if_exists=True,
    ).to_sql()
    assert alter_sql == (
        "ALTER TYPE IF EXISTS \"db\".\"app\".\"age\" SET COMMENT = 'new comment'"
    )
    assert alter_params == ()

    unset_sql, _ = SnowflakeAlterTypeExpression(
        dialect,
        Type(dialect, "age"),
        SnowflakeUnsetTypeCommentAction(dialect),
    ).to_sql()
    assert unset_sql == 'ALTER TYPE "age" UNSET COMMENT'

    drop_sql, drop_params = SnowflakeDropTypeExpression(
        dialect,
        Type(dialect, "age", schema_name="app"),
    ).to_sql()
    assert drop_sql == 'DROP TYPE "app"."age"'
    assert drop_params == ()


def test_object_type_definition_constructs_from_ddl_surface():
    dialect = _dialect()
    definition = SnowflakeObjectTypeDefinition(
        dialect,
        [
            SnowflakeTypeField(dialect, "street", SnowflakeVarcharType(dialect, length=100)),
            ("city", SnowflakeVarcharType(dialect, length=50)),
        ],
    )

    sql, params = SnowflakeCreateTypeExpression(
        dialect,
        Type(dialect, "address", schema_name="app"),
        definition,
        if_not_exists=True,
    ).to_sql()

    assert sql == (
        'CREATE TYPE IF NOT EXISTS "app"."address" '
        'AS OBJECT("street" VARCHAR(100), "city" VARCHAR(50))'
    )
    assert params == ()
