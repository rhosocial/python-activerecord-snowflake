# tests/rhosocial/activerecord_snowflake_test/feature/backend/dialect/test_dialect.py
"""Tests for SnowflakeDialect formatting and capability detection."""
import pytest

from rhosocial.activerecord.backend.impl.snowflake.dialect import SnowflakeDialect
from rhosocial.activerecord.backend.impl.snowflake.expression.types.types import (
    SnowflakeVarcharType,
    SnowflakeNumberType,
    SnowflakeBooleanType,
    SnowflakeTimestampLtzType,
    SnowflakeTimestampNtzType,
    SnowflakeTimestampTzType,
    SnowflakeDateType,
    SnowflakeTimeType,
    SnowflakeBinaryType,
    SnowflakeVariantType,
    SnowflakeArrayType,
    SnowflakeObjectType,
    SnowflakeGeographyType,
    SnowflakeGeometryType,
)


@pytest.fixture
def dialect():
    return SnowflakeDialect(version=(8, 0, 0))


class TestSnowflakeDialectFormatting:
    """Test SQL formatting methods."""

    def test_format_identifier(self, dialect):
        assert dialect.format_identifier("table_name") == '"table_name"'

    def test_format_identifier_special_chars(self, dialect):
        assert dialect.format_identifier("my-table") == '"my-table"'
        assert dialect.format_identifier("My Table") == '"My Table"'

    def test_get_parameter_placeholder(self, dialect):
        assert dialect.get_parameter_placeholder() == "%s"
        assert dialect.get_parameter_placeholder(0) == "%s"
        assert dialect.get_parameter_placeholder(5) == "%s"


class TestSnowflakeQualifyClauseAssembly:
    """Test QUALIFY clause rendering within QueryStatement."""

    def test_qualify_before_order_by(self, dialect):
        """QUALIFY must be emitted once and placed before ORDER BY."""
        from rhosocial.activerecord.backend.expression import (
            Column,
            FunctionCall,
            OrderByClause,
            Parameter,
            QualifyClause,
            QueryStatement,
        )
        from rhosocial.activerecord.backend.expression.objects import Table

        query = QueryStatement(
            dialect,
            select=[Column(dialect, "id"), Column(dialect, "name")],
            from_=Table(dialect, "users"),
            qualify=QualifyClause(
                dialect,
                FunctionCall(dialect, "ROW_NUMBER") <= Parameter(dialect, 3),
            ),
            order_by=OrderByClause(
                dialect, expressions=[(Column(dialect, "id"), "ASC")]
            ),
        )
        sql, params = query.to_sql()
        assert sql.count("QUALIFY") == 1
        assert sql.index("QUALIFY") < sql.index("ORDER BY")
        assert "QUALIFY ROW_NUMBER() <= %s ORDER BY" in sql
        assert params == (3,)


class TestSnowflakeDialectCapabilities:
    """Test supports_* capability detection methods."""

    def test_supports_cte(self, dialect):
        assert dialect.supports_cte() is True

    def test_supports_recursive_cte(self, dialect):
        assert dialect.supports_recursive_cte() is True

    def test_supports_window_functions(self, dialect):
        assert dialect.supports_window_functions() is True

    def test_supports_json_operations(self, dialect):
        assert dialect.supports_json_operations() is True

    def test_supports_merge(self, dialect):
        assert dialect.supports_merge() is True

    def test_supports_qualify_clause(self, dialect):
        assert dialect.supports_qualify_clause() is True

    def test_supports_upsert(self, dialect):
        assert dialect.supports_upsert() is True
        # MERGE is a separate statement, not an INSERT conflict clause.
        assert dialect.supports_on_conflict_clause() is False
        assert dialect.supports_on_conflict_target() is False
        assert dialect.supports_on_conflict_do_nothing() is False
        assert dialect.supports_on_conflict_do_update() is False
        assert dialect.supports_on_conflict_update_where() is False

    def test_supports_lateral_join(self, dialect):
        assert dialect.supports_lateral_join() is True

    def test_supports_explain(self, dialect):
        assert dialect.supports_explain() is True

    def test_supports_advanced_grouping(self, dialect):
        assert dialect.supports_advanced_grouping() is True

    def test_supports_arrays(self, dialect):
        assert dialect.supports_arrays() is True

    def test_supports_schema(self, dialect):
        assert dialect.supports_schema() is True

    def test_supports_views(self, dialect):
        assert dialect.supports_views() is True

    def test_supports_introspection(self, dialect):
        assert dialect.supports_introspection() is True

    def test_supports_filter_clause(self, dialect):
        assert dialect.supports_filter_clause() is True

    def test_supports_indexes(self, dialect):
        """Ordinary tables have no indexes; clustering keys are not indexes.

        ``CREATE INDEX`` is hybrid-table only and this backend models no hybrid
        table, so the honest answer is False. See
        ``ddl.test_snowflake_index_capabilities`` for the full probe set.
        """
        assert dialect.supports_indexes() is False

    def test_supports_constraints(self, dialect):
        assert dialect.supports_constraints() is True

    def test_supports_sequence(self, dialect):
        assert dialect.supports_sequence() is True

    def test_sequence_option_probes(self, dialect):
        """Every sequence option core can ask for has its own answer here.

        The answers are the Snowflake reference's, not core's defaults: START,
        INCREMENT and ORDER are accepted; MINVALUE, MAXVALUE, CYCLE, CACHE and
        OWNED BY are not.
        """
        assert dialect.supports_create_sequence() is True
        assert dialect.supports_drop_sequence() is True
        assert dialect.supports_alter_sequence() is True
        assert dialect.supports_sequence_if_not_exists() is True
        assert dialect.supports_sequence_if_exists() is True
        assert dialect.supports_sequence_start() is True
        assert dialect.supports_alter_sequence_start() is False
        assert dialect.supports_sequence_increment() is True
        assert dialect.supports_sequence_order() is True
        assert dialect.supports_sequence_minvalue() is False
        assert dialect.supports_sequence_maxvalue() is False
        assert dialect.supports_sequence_cycle() is False
        assert dialect.supports_sequence_cache() is False
        assert dialect.supports_sequence_owned_by() is False

    def test_identity_probes(self, dialect):
        """Every identity probe core can ask for has its own answer here.

        The answers are the Snowflake reference's: ``IDENTITY`` accepts a start
        value, an increment and the ``ORDER`` / ``NOORDER`` tail; ``GENERATED
        ALWAYS``, MINVALUE, MAXVALUE, CYCLE and CACHE have no spelling in its
        column property; and the bare ``AUTO_INCREMENT`` marker is not
        Snowflake's word -- its keyword is ``AUTOINCREMENT``, one word, and it
        is parameterised like ``IDENTITY``.
        """
        assert dialect.supports_identity_column() is True
        assert dialect.supports_identity_generation_always() is False
        assert dialect.supports_identity_start() is True
        assert dialect.supports_identity_increment() is True
        assert dialect.supports_identity_minvalue() is False
        assert dialect.supports_identity_maxvalue() is False
        assert dialect.supports_identity_cycle() is False
        assert dialect.supports_identity_order() is True
        assert dialect.supports_identity_cache() is False
        assert dialect.supports_auto_increment_column() is False

    def test_supports_explicit_inner_join(self, dialect):
        assert dialect.supports_explicit_inner_join() is True

    def test_supports_modify_column(self, dialect):
        assert dialect.supports_modify_column() is True

    def test_returning_clause_is_never_supported(self):
        """Snowflake has no DML RETURNING, whatever the connector version says.

        ``LAST_QUERY_ID`` plus ``RESULT_SCAN`` only reports the inserted row
        count for an INSERT, so it cannot stand in for a ``RETURNING`` result
        row.  The probes stay constant ``False`` instead of tracking a version
        floor that never bought the feature.
        """
        for version in ((7, 31, 0), (7, 32, 0), (8, 0, 0), (10, 2, 0)):
            checked = SnowflakeDialect(version=version)
            assert checked.supports_returning_insert() is False
            assert checked.supports_returning_update() is False
            assert checked.supports_returning_delete() is False

    def test_returning_predicates_do_not_raise_without_a_version(self):
        """An unconfirmed version is "not supported", not an exception.

        A capability probe is asked precisely when the caller cannot assume
        the answer is yes, so an unadapted dialect answers False instead of
        raising DialectNotAdaptedException.
        """
        unknown = SnowflakeDialect(version=None)
        assert unknown.supports_returning_insert() is False
        assert unknown.supports_returning_update() is False
        assert unknown.supports_returning_delete() is False

    def test_supports_offset_without_limit(self, dialect):
        assert dialect.supports_offset_without_limit() is True

    def test_supports_for_update(self, dialect):
        assert dialect.supports_for_update() is False

    def test_supports_union(self, dialect):
        assert dialect.supports_union() is True

    def test_supports_intersect(self, dialect):
        assert dialect.supports_intersect() is True

    def test_supports_except(self, dialect):
        assert dialect.supports_except() is True

    def test_supports_set_operation_order_by(self, dialect):
        assert dialect.supports_set_operation_order_by() is True

    def test_supports_set_operation_limit_offset(self, dialect):
        assert dialect.supports_set_operation_limit_offset() is True

    # ``supports_set_operation_for_update`` is deliberately absent. It gated the
    # ``for_update_clause`` trailing parameter the core ``SetOperation`` node used
    # to carry; that parameter is abolished, so the probe lost its subject and
    # core no longer declares a default for it. Snowflake's mixin never declared
    # its own, so there is nothing left to assert.


class TestSnowflakeSpecificCapabilities:
    """Test Snowflake-specific capability detection."""

    def test_supports_time_travel(self, dialect):
        assert dialect.supports_time_travel() is True

    def test_supports_variant_type(self, dialect):
        assert dialect.supports_variant_type() is True

    def test_supports_array_type(self, dialect):
        assert dialect.supports_array_type() is True

    def test_supports_clone(self, dialect):
        assert dialect.supports_clone() is True

    def test_supports_stages(self, dialect):
        assert dialect.supports_stages() is True


class TestSnowflakeSpecificFormatting:
    """Test Snowflake-specific SQL formatting."""

    def test_format_variant_path_access(self, dialect):
        from rhosocial.activerecord.backend.impl.snowflake.expression.functions.variant import (
            SnowflakeVariantPathAccessExpression,
        )
        expr = SnowflakeVariantPathAccessExpression(dialect, "data", "key.nested")
        result, _ = expr.to_sql()
        assert result == "data:key.nested"

    def test_format_variant_cast(self, dialect):
        from rhosocial.activerecord.backend.impl.snowflake.expression.functions.variant import (
            SnowflakeVariantCastExpression,
        )
        expr = SnowflakeVariantCastExpression(dialect, "data", "count", "NUMBER")
        result, _ = expr.to_sql()
        assert result == "data:count::NUMBER"


class TestSnowflakeDataTypeFormatting:
    """Test Snowflake-specific DataType subclass formatting."""

    def test_varchar_type(self, dialect):
        t = SnowflakeVarcharType(dialect, length=256)
        sql, params = t.to_sql()
        assert sql == "VARCHAR(256)"
        assert params == ()

    def test_varchar_type_default(self, dialect):
        # An undeclared width stays undeclared in the SQL; the server applies
        # "If no length is specified, the default is 16777216." Core no longer
        # resolves default parameters onto a type.
        t = SnowflakeVarcharType(dialect)
        sql, params = t.to_sql()
        assert sql == "VARCHAR"
        assert params == ()

    def test_number_type(self, dialect):
        t = SnowflakeNumberType(dialect, precision=38, scale=2)
        sql, params = t.to_sql()
        assert sql == "NUMBER(38, 2)"

    def test_number_type_precision_only(self, dialect):
        # Only the declared precision is written; the server applies its
        # documented default scale of 0.
        t = SnowflakeNumberType(dialect, precision=10)
        sql, params = t.to_sql()
        assert sql == "NUMBER(10)"

    def test_number_type_default(self, dialect):
        # A bare ``NUMBER`` stays bare in the SQL; the server applies its
        # documented default of NUMBER(38, 0).
        t = SnowflakeNumberType(dialect)
        sql, params = t.to_sql()
        assert sql == "NUMBER"

    def test_boolean_type(self, dialect):
        t = SnowflakeBooleanType(dialect)
        sql, params = t.to_sql()
        assert sql == "BOOLEAN"

    def test_timestamp_ltz(self, dialect):
        t = SnowflakeTimestampLtzType(dialect)
        sql, params = t.to_sql()
        assert sql == "TIMESTAMP_LTZ"

    def test_timestamp_ltz_with_precision(self, dialect):
        t = SnowflakeTimestampLtzType(dialect, precision=3)
        sql, params = t.to_sql()
        assert sql == "TIMESTAMP_LTZ(3)"

    def test_timestamp_ntz(self, dialect):
        t = SnowflakeTimestampNtzType(dialect)
        sql, params = t.to_sql()
        assert sql == "TIMESTAMP_NTZ"

    def test_timestamp_tz(self, dialect):
        t = SnowflakeTimestampTzType(dialect)
        sql, params = t.to_sql()
        assert sql == "TIMESTAMP_TZ"

    def test_date_type(self, dialect):
        t = SnowflakeDateType(dialect)
        sql, params = t.to_sql()
        assert sql == "DATE"

    def test_time_type(self, dialect):
        t = SnowflakeTimeType(dialect, precision=6)
        sql, params = t.to_sql()
        assert sql == "TIME(6)"

    def test_time_type_default(self, dialect):
        t = SnowflakeTimeType(dialect)
        sql, params = t.to_sql()
        assert sql == "TIME"

    def test_binary_type(self, dialect):
        t = SnowflakeBinaryType(dialect)
        sql, params = t.to_sql()
        assert sql == "BINARY"

    def test_binary_type_with_length(self, dialect):
        t = SnowflakeBinaryType(dialect, length=1024)
        sql, params = t.to_sql()
        assert sql == "BINARY(1024)"

    def test_variant_type(self, dialect):
        t = SnowflakeVariantType(dialect)
        sql, params = t.to_sql()
        assert sql == "VARIANT"

    def test_array_type(self, dialect):
        t = SnowflakeArrayType(dialect)
        sql, params = t.to_sql()
        assert sql == "ARRAY"

    def test_object_type(self, dialect):
        t = SnowflakeObjectType(dialect)
        sql, params = t.to_sql()
        assert sql == "OBJECT"

    def test_geography_type(self, dialect):
        t = SnowflakeGeographyType(dialect)
        sql, params = t.to_sql()
        assert sql == "GEOGRAPHY"

    def test_geometry_type(self, dialect):
        t = SnowflakeGeometryType(dialect)
        sql, params = t.to_sql()
        assert sql == "GEOMETRY"

    def test_snowflake_type_family_formatters(self, dialect):
        # The old registry is gone: support is now stated
        # by the naming-convention formatters and the version-gated probes.
        names = (
            "snowflake_varchar", "snowflake_number", "snowflake_boolean",
            "snowflake_timestamp_ltz", "snowflake_timestamp_ntz",
            "snowflake_timestamp_tz", "snowflake_variant", "snowflake_array",
            "snowflake_object", "snowflake_geography", "snowflake_geometry",
            "snowflake_date", "snowflake_time", "snowflake_blob",
        )
        for name in names:
            assert callable(getattr(dialect, f"format_data_type_{name}", None)), name
        assert callable(dialect.supports_data_type_snowflake_uuid)
        assert callable(dialect.supports_data_type_snowflake_user_defined)


class TestSnowflakeDialectVersion:
    """Test version-aware behavior."""

    def test_default_version(self):
        d = SnowflakeDialect()
        assert d.version == (8, 0, 0)

    def test_custom_version(self):
        d = SnowflakeDialect(version=(7, 42, 1))
        assert d.version == (7, 42, 1)
