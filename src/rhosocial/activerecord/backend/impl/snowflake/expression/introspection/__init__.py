# rhosocial/activerecord/backend/impl/snowflake/expression/introspection/__init__.py
"""Expression namespace: introspection.

Snowflake catalog/server introspection nodes.

Public names are re-exported lazily (PEP 562): importing this package does not
import any concrete submodule, so the namespace cannot take part in an import
cycle. Each name resolves to the module that declares it and is cached on
first access."""

import importlib

# Public name -> defining module. Private names here stay reachable
# through this package but are not part of __all__.
_EXPORTS = {
    'BaseExpression': 'rhosocial.activerecord.backend.impl.snowflake.expression.introspection.show',
    'Enum': 'rhosocial.activerecord.backend.impl.snowflake.expression.introspection.show',
    'IntrospectionExpression': 'rhosocial.activerecord.backend.impl.snowflake.expression.introspection.introspection',
    'ItemKind': 'rhosocial.activerecord.backend.impl.snowflake.expression.introspection.introspection',
    'Optional': 'rhosocial.activerecord.backend.impl.snowflake.expression.introspection.introspection',
    'SnowflakeDatabaseListQueryStatement': 'rhosocial.activerecord.backend.impl.snowflake.expression.introspection.introspection',
    'SnowflakeFileFormatListQueryStatement': 'rhosocial.activerecord.backend.impl.snowflake.expression.introspection.introspection',
    'SnowflakeFunctionListQueryStatement': 'rhosocial.activerecord.backend.impl.snowflake.expression.introspection.introspection',
    'SnowflakeObjectExistsQueryStatement': 'rhosocial.activerecord.backend.impl.snowflake.expression.introspection.introspection',
    'SnowflakePipeListQueryStatement': 'rhosocial.activerecord.backend.impl.snowflake.expression.introspection.introspection',
    'SnowflakeProcedureListQueryStatement': 'rhosocial.activerecord.backend.impl.snowflake.expression.introspection.introspection',
    'SnowflakeSchemaListQueryStatement': 'rhosocial.activerecord.backend.impl.snowflake.expression.introspection.introspection',
    'SnowflakeSequenceListQueryStatement': 'rhosocial.activerecord.backend.impl.snowflake.expression.introspection.introspection',
    'SnowflakeShowObjectType': 'rhosocial.activerecord.backend.impl.snowflake.expression.introspection.show',
    'SnowflakeShowScope': 'rhosocial.activerecord.backend.impl.snowflake.expression.introspection.show',
    'SnowflakeShowStatement': 'rhosocial.activerecord.backend.impl.snowflake.expression.introspection.show',
    'SnowflakeStageListQueryStatement': 'rhosocial.activerecord.backend.impl.snowflake.expression.introspection.introspection',
    'SnowflakeStreamListQueryStatement': 'rhosocial.activerecord.backend.impl.snowflake.expression.introspection.introspection',
    'SnowflakeTableStateQueryStatement': 'rhosocial.activerecord.backend.impl.snowflake.expression.introspection.introspection',
    'SnowflakeTableStorageMetricsQueryStatement': 'rhosocial.activerecord.backend.impl.snowflake.expression.introspection.introspection',
    'SnowflakeTaskListQueryStatement': 'rhosocial.activerecord.backend.impl.snowflake.expression.introspection.introspection',
    'SnowflakeWarehouseListQueryStatement': 'rhosocial.activerecord.backend.impl.snowflake.expression.introspection.introspection',
    'TYPE_CHECKING': 'rhosocial.activerecord.backend.impl.snowflake.expression.introspection.show',
    'as_member': 'rhosocial.activerecord.backend.impl.snowflake.expression.introspection.introspection',
}

__all__ = [
    'BaseExpression',
    'Enum',
    'IntrospectionExpression',
    'ItemKind',
    'Optional',
    'SnowflakeDatabaseListQueryStatement',
    'SnowflakeFileFormatListQueryStatement',
    'SnowflakeFunctionListQueryStatement',
    'SnowflakeObjectExistsQueryStatement',
    'SnowflakePipeListQueryStatement',
    'SnowflakeProcedureListQueryStatement',
    'SnowflakeSchemaListQueryStatement',
    'SnowflakeSequenceListQueryStatement',
    'SnowflakeShowObjectType',
    'SnowflakeShowScope',
    'SnowflakeShowStatement',
    'SnowflakeStageListQueryStatement',
    'SnowflakeStreamListQueryStatement',
    'SnowflakeTableStateQueryStatement',
    'SnowflakeTableStorageMetricsQueryStatement',
    'SnowflakeTaskListQueryStatement',
    'SnowflakeWarehouseListQueryStatement',
    'TYPE_CHECKING',
    'as_member',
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
