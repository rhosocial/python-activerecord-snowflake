"""Snowflake schema-level user-defined TYPE DDL unit tests."""

import pytest

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError
from rhosocial.activerecord.backend.dialect.protocols import (
    AlterTypeSupport,
    CreateTypeSupport,
    DropTypeSupport,
    TypeObjectSupport,
)
from rhosocial.activerecord.backend.expression.objects import Type
from rhosocial.activerecord.backend.expression.statements.ddl_type import (
    AlterTypeStatement,
    CreateTypeStatement,
    DropTypeStatement,
    TypeDefinition,
)
from rhosocial.activerecord.backend.impl.snowflake.expression import (
    SnowflakeAlterTypeExpression,
    SnowflakeCreateTypeExpression,
    SnowflakeDropTypeExpression,
    SnowflakeObjectTypeDefinition,
    SnowflakeScalarTypeDefinition,
    SnowflakeSetTypeCommentAction,
    SnowflakeTypeField,
    SnowflakeUnsetTypeCommentAction,
    SnowflakeUserDefinedType,
)
from rhosocial.activerecord.backend.impl.snowflake.mixins import SnowflakeTypeDDLMixin
from rhosocial.activerecord.backend.impl.snowflake.dialect import SnowflakeDialect
from rhosocial.activerecord.backend.impl.snowflake.expression.types.types import (
    SnowflakeArrayType,
    SnowflakeNumberType,
    SnowflakeObjectType,
    SnowflakeVarcharType,
)


def _dialect(version=(10, 8, 0)):
    return SnowflakeDialect(version=version)


def test_capabilities_protocol_and_mro():
    dialect = _dialect()

    assert dialect.supports_type_objects() is True
    assert dialect.supports_create_type() is True
    assert dialect.supports_alter_type() is True
    assert dialect.supports_drop_type() is True
    assert dialect.supports_create_type_if_not_exists() is True
    assert dialect.supports_create_type_or_replace() is True
    assert dialect.supports_alter_type_if_exists() is True
    assert dialect.supports_drop_type_if_exists() is False
    assert dialect.supported_type_definitions() == (
        SnowflakeScalarTypeDefinition,
        SnowflakeObjectTypeDefinition,
    )
    # Naming the type is one protocol; declaring it is one per statement.
    assert isinstance(dialect, TypeObjectSupport)
    assert isinstance(dialect, CreateTypeSupport)
    assert isinstance(dialect, AlterTypeSupport)
    assert isinstance(dialect, DropTypeSupport)
    assert SnowflakeDialect.format_type_definition is SnowflakeTypeDDLMixin.format_type_definition

    mro = SnowflakeDialect.__mro__
    assert SnowflakeTypeDDLMixin in mro
    # CREATE TYPE is satisfied structurally, so the protocol is not an MRO member.
    assert CreateTypeSupport not in mro


def test_version_boundary_and_low_version_fail_fast():
    dialect = _dialect((10, 7, 99))
    scalar = SnowflakeScalarTypeDefinition(
        dialect,
        SnowflakeNumberType(dialect, precision=3, scale=0),
    )
    object_definition = SnowflakeObjectTypeDefinition(
        dialect,
        {"street": SnowflakeVarcharType(dialect, length=100)},
    )
    field = SnowflakeTypeField(
        dialect,
        "street",
        SnowflakeVarcharType(dialect, length=100),
    )
    set_action = SnowflakeSetTypeCommentAction(dialect, "comment")
    reference = SnowflakeUserDefinedType(dialect, type_name="age")
    statements = [
        CreateTypeStatement(dialect, Type(dialect, "age"), scalar),
        AlterTypeStatement(dialect, Type(dialect, "age"), set_action),
        DropTypeStatement(dialect, Type(dialect, "age")),
    ]

    assert dialect.supports_type_objects() is False
    assert dialect.supports_create_type() is False
    assert dialect.supports_alter_type() is False
    assert dialect.supports_drop_type() is False
    assert dialect.supported_type_definitions() == ()
    assert dialect.supports_data_type_snowflake_user_defined() is False

    for expression in [
        scalar,
        object_definition,
        field,
        set_action,
        reference,
        *statements,
    ]:
        with pytest.raises(UnsupportedFeatureError):
            expression.to_sql()


def test_scalar_create_type_renders_schema_qualification():
    dialect = _dialect()
    definition = SnowflakeScalarTypeDefinition(
        dialect,
        SnowflakeNumberType(dialect, precision=3, scale=0),
    )

    expression = CreateTypeStatement(
        dialect,
        Type(dialect, "age", schema_name="app"),
        definition,
    )

    assert definition.to_sql() == ("AS NUMBER(3, 0)", ())
    assert expression.to_sql() == (
        'CREATE TYPE "app"."age" AS NUMBER(3, 0)',
        (),
    )


def test_create_options_are_rendered_in_snowflake_order():
    dialect = _dialect()
    definition = SnowflakeScalarTypeDefinition(
        dialect,
        # A bare ``SnowflakeVarcharType`` renders as ``VARCHAR``; the server
        # applies its documented default width of 16777216. The options
        # ordering is what this test is about, not the width.
        SnowflakeVarcharType(dialect),
    )

    replace = SnowflakeCreateTypeExpression(
        dialect,
        Type(dialect, "label"),
        definition,
        or_replace=True,
    )
    create_if_missing = SnowflakeCreateTypeExpression(
        dialect,
        Type(dialect, "label"),
        definition,
        if_not_exists=True,
    )

    assert replace.to_sql() == (
        'CREATE OR REPLACE TYPE "label" AS VARCHAR',
        (),
    )
    assert create_if_missing.to_sql() == (
        'CREATE TYPE IF NOT EXISTS "label" AS VARCHAR',
        (),
    )
    with pytest.raises(ValueError, match="mutually exclusive"):
        SnowflakeCreateTypeExpression(
            dialect,
            Type(dialect, "label"),
            definition,
            if_not_exists=True,
            or_replace=True,
        )


def test_create_type_qualification_and_comment_are_safely_quoted():
    dialect = _dialect()
    definition = SnowflakeScalarTypeDefinition(
        dialect,
        SnowflakeNumberType(dialect, precision=3, scale=0),
    )
    expression = SnowflakeCreateTypeExpression(
        dialect,
        Type(
            dialect,
            "age type",
            catalog_name='DB"name',
            schema_name='S"chema',
        ),
        definition,
        comment="owner's type",
    )

    assert expression.to_sql() == (
        'CREATE TYPE "DB""name"."S""chema"."age type" AS NUMBER(3, 0) COMMENT = \'owner\'\'s type\'',
        (),
    )


def test_object_type_definition_renders_typed_object_fields():
    dialect = _dialect()
    definition = SnowflakeObjectTypeDefinition(
        dialect,
        {
            "street": SnowflakeVarcharType(dialect, length=100),
            "segments": SnowflakeArrayType(dialect),
        },
    )
    expression = SnowflakeCreateTypeExpression(
        dialect,
        Type(dialect, "address", catalog_name="DB", schema_name="APP"),
        definition,
    )

    assert definition.to_sql() == (
        'AS OBJECT("street" VARCHAR(100), "segments" ARRAY)',
        (),
    )
    assert expression.to_sql() == (
        'CREATE TYPE "DB"."APP"."address" AS OBJECT("street" VARCHAR(100), "segments" ARRAY)',
        (),
    )


def test_object_type_field_validation_and_type_kind_separation():
    dialect = _dialect()
    data_type = SnowflakeVarcharType(dialect, length=20)

    with pytest.raises(ValueError, match="at least one field"):
        SnowflakeObjectTypeDefinition(dialect, [])
    with pytest.raises(ValueError, match="unique"):
        SnowflakeObjectTypeDefinition(
            dialect,
            [("name", data_type), {"name": data_type}],
        )
    with pytest.raises(TypeError, match="DataType"):
        SnowflakeObjectTypeDefinition(dialect, [("name", object())])

    assert isinstance(SnowflakeObjectType(dialect), TypeDefinition) is False
    assert isinstance(SnowflakeArrayType(dialect), TypeDefinition) is False
    assert isinstance(SnowflakeObjectTypeDefinition(dialect, [("name", data_type)]), TypeDefinition)


def test_scalar_udt_rejects_another_udt_as_base_type():
    dialect = _dialect()
    reference = SnowflakeUserDefinedType(
        dialect,
        type_name="age",
        database_name="DB",
        schema_name="APP",
    )
    definition = SnowflakeScalarTypeDefinition(dialect, reference)

    assert reference.to_sql() == (
        '"DB"."APP"."age"',
        (),
    )
    with pytest.raises(UnsupportedFeatureError, match="another UDT"):
        definition.to_sql()


def test_alter_type_set_and_unset_comment_actions():
    dialect = _dialect()
    set_action = SnowflakeSetTypeCommentAction(dialect, "owner's type")
    set_expression = SnowflakeAlterTypeExpression(
        dialect,
        Type(dialect, "age", catalog_name="DB", schema_name="APP"),
        set_action,
        if_exists=True,
    )
    unset_expression = AlterTypeStatement(
        dialect,
        Type(dialect, "age", schema_name="APP"),
        SnowflakeUnsetTypeCommentAction(dialect),
    )

    assert set_expression.to_sql() == (
        'ALTER TYPE IF EXISTS "DB"."APP"."age" SET COMMENT = \'owner\'\'s type\'',
        (),
    )
    assert unset_expression.to_sql() == (
        'ALTER TYPE "APP"."age" UNSET COMMENT',
        (),
    )


def test_drop_type_has_no_if_exists_cascade_or_restrict():
    dialect = _dialect()
    expression = SnowflakeDropTypeExpression(
        dialect,
        Type(dialect, "age", catalog_name="DB", schema_name="APP"),
    )

    assert expression.to_sql() == (
        'DROP TYPE "DB"."APP"."age"',
        (),
    )

    with pytest.raises(UnsupportedFeatureError, match="IF EXISTS"):
        DropTypeStatement(dialect, Type(dialect, "age"), if_exists=True).to_sql()
    with pytest.raises(UnsupportedFeatureError, match="CASCADE"):
        SnowflakeDropTypeExpression(
            dialect, Type(dialect, "age"), cascade=True
        ).to_sql()
    with pytest.raises(UnsupportedFeatureError, match="RESTRICT"):
        SnowflakeDropTypeExpression(
            dialect, Type(dialect, "age"), restrict=True
        ).to_sql()

    expression.cascade = True
    with pytest.raises(UnsupportedFeatureError, match="CASCADE"):
        expression.to_sql()


def test_public_exports_include_udt_ddl_api():
    from rhosocial.activerecord.backend.impl.snowflake.expression import (
        SnowflakeUserDefinedType,
        SnowflakeTypeField,
        SnowflakeScalarTypeDefinition,
        SnowflakeObjectTypeDefinition,
        SnowflakeSetTypeCommentAction,
        SnowflakeUnsetTypeCommentAction,
        SnowflakeCreateTypeExpression,
        SnowflakeAlterTypeExpression,
        SnowflakeDropTypeExpression,
    )
    from rhosocial.activerecord.backend.impl.snowflake.mixins import SnowflakeTypeDDLMixin

    for cls in (
        SnowflakeUserDefinedType,
        SnowflakeTypeField,
        SnowflakeScalarTypeDefinition,
        SnowflakeObjectTypeDefinition,
        SnowflakeSetTypeCommentAction,
        SnowflakeUnsetTypeCommentAction,
        SnowflakeCreateTypeExpression,
        SnowflakeAlterTypeExpression,
        SnowflakeDropTypeExpression,
        SnowflakeTypeDDLMixin,
    ):
        assert isinstance(cls, type)
