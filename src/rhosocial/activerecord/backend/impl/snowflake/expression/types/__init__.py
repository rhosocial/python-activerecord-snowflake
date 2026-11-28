# rhosocial/activerecord/backend/impl/snowflake/expression/types/__init__.py
"""Expression namespace: types.

Snowflake data-type nodes.

Public names are re-exported lazily (PEP 562): importing this package does not
import any concrete submodule, so the namespace cannot take part in an import
cycle. Each name resolves to the module that declares it and is cached on
first access."""

import importlib

# Public name -> defining module. Private names here stay reachable
# through this package but are not part of __all__.
_EXPORTS = {
    'ArrayType': 'rhosocial.activerecord.backend.impl.snowflake.expression.types.types',
    'BlobType': 'rhosocial.activerecord.backend.impl.snowflake.expression.types.types',
    'BooleanType': 'rhosocial.activerecord.backend.impl.snowflake.expression.types.types',
    'DataType': 'rhosocial.activerecord.backend.impl.snowflake.expression.types.types',
    'DateType': 'rhosocial.activerecord.backend.impl.snowflake.expression.types.types',
    'DecimalType': 'rhosocial.activerecord.backend.impl.snowflake.expression.types.types',
    'FloatType': 'rhosocial.activerecord.backend.impl.snowflake.expression.types.types',
    'IntegerType': 'rhosocial.activerecord.backend.impl.snowflake.expression.types.types',
    'JsonType': 'rhosocial.activerecord.backend.impl.snowflake.expression.types.types',
    'Optional': 'rhosocial.activerecord.backend.impl.snowflake.expression.types.types',
    'SnowflakeArrayType': 'rhosocial.activerecord.backend.impl.snowflake.expression.types.types',
    'SnowflakeBinaryType': 'rhosocial.activerecord.backend.impl.snowflake.expression.types.types',
    'SnowflakeBooleanType': 'rhosocial.activerecord.backend.impl.snowflake.expression.types.types',
    'SnowflakeDateType': 'rhosocial.activerecord.backend.impl.snowflake.expression.types.types',
    'SnowflakeFloatType': 'rhosocial.activerecord.backend.impl.snowflake.expression.types.types',
    'SnowflakeGeographyType': 'rhosocial.activerecord.backend.impl.snowflake.expression.types.types',
    'SnowflakeGeometryType': 'rhosocial.activerecord.backend.impl.snowflake.expression.types.types',
    'SnowflakeNumberType': 'rhosocial.activerecord.backend.impl.snowflake.expression.types.types',
    'SnowflakeObjectType': 'rhosocial.activerecord.backend.impl.snowflake.expression.types.types',
    'SnowflakeTimeType': 'rhosocial.activerecord.backend.impl.snowflake.expression.types.types',
    'SnowflakeTimestampLtzType': 'rhosocial.activerecord.backend.impl.snowflake.expression.types.types',
    'SnowflakeTimestampNtzType': 'rhosocial.activerecord.backend.impl.snowflake.expression.types.types',
    'SnowflakeTimestampTzType': 'rhosocial.activerecord.backend.impl.snowflake.expression.types.types',
    'SnowflakeUserDefinedType': 'rhosocial.activerecord.backend.impl.snowflake.expression.types.types',
    'SnowflakeUuidType': 'rhosocial.activerecord.backend.impl.snowflake.expression.types.types',
    'SnowflakeVarcharType': 'rhosocial.activerecord.backend.impl.snowflake.expression.types.types',
    'SnowflakeVariantType': 'rhosocial.activerecord.backend.impl.snowflake.expression.types.types',
    'TYPE_CHECKING': 'rhosocial.activerecord.backend.impl.snowflake.expression.types.types',
    'TimeType': 'rhosocial.activerecord.backend.impl.snowflake.expression.types.types',
    'TimestampType': 'rhosocial.activerecord.backend.impl.snowflake.expression.types.types',
    'UUIDType': 'rhosocial.activerecord.backend.impl.snowflake.expression.types.types',
    'VarCharType': 'rhosocial.activerecord.backend.impl.snowflake.expression.types.types',
}

__all__ = [
    'ArrayType',
    'BlobType',
    'BooleanType',
    'DataType',
    'DateType',
    'DecimalType',
    'FloatType',
    'IntegerType',
    'JsonType',
    'Optional',
    'SnowflakeArrayType',
    'SnowflakeBinaryType',
    'SnowflakeBooleanType',
    'SnowflakeDateType',
    'SnowflakeFloatType',
    'SnowflakeGeographyType',
    'SnowflakeGeometryType',
    'SnowflakeNumberType',
    'SnowflakeObjectType',
    'SnowflakeTimeType',
    'SnowflakeTimestampLtzType',
    'SnowflakeTimestampNtzType',
    'SnowflakeTimestampTzType',
    'SnowflakeUserDefinedType',
    'SnowflakeUuidType',
    'SnowflakeVarcharType',
    'SnowflakeVariantType',
    'TYPE_CHECKING',
    'TimeType',
    'TimestampType',
    'UUIDType',
    'VarCharType',
]


def __getattr__(name):
    """Resolve a public name from this namespace lazily (no import cycles)."""
    module_name = _EXPORTS.get(name)
    if module_name is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    module = importlib.import_module(module_name)
    value = vars(module)[name]
    globals()[name] = value
    return value
