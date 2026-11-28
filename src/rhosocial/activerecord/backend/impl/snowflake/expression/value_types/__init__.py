# rhosocial/activerecord/backend/impl/snowflake/expression/value_types/__init__.py
"""Expression namespace: value_types.

Snowflake value nodes.

Public names are re-exported lazily (PEP 562): importing this package does not
import any concrete submodule, so the namespace cannot take part in an import
cycle. Each name resolves to the module that declares it and is cached on
first access."""

import importlib

# Public name -> defining module. Private names here stay reachable
# through this package but are not part of __all__.
_EXPORTS = {
    'AllColumnsWildcard': 'rhosocial.activerecord.backend.impl.snowflake.expression.value_types.wildcard',
    'BaseExpression': 'rhosocial.activerecord.backend.impl.snowflake.expression.value_types.identifier',
    'Optional': 'rhosocial.activerecord.backend.impl.snowflake.expression.value_types.wildcard',
    'RowCountWildcard': 'rhosocial.activerecord.backend.impl.snowflake.expression.value_types.wildcard',
    'Sequence': 'rhosocial.activerecord.backend.impl.snowflake.expression.value_types.wildcard',
    'SnowflakeAllColumnsWildcard': 'rhosocial.activerecord.backend.impl.snowflake.expression.value_types.wildcard',
    'SnowflakeIdentifierExpression': 'rhosocial.activerecord.backend.impl.snowflake.expression.value_types.identifier',
    'SnowflakeRowCountWildcard': 'rhosocial.activerecord.backend.impl.snowflake.expression.value_types.wildcard',
    'TYPE_CHECKING': 'rhosocial.activerecord.backend.impl.snowflake.expression.value_types.identifier',
    'Union': 'rhosocial.activerecord.backend.impl.snowflake.expression.value_types.wildcard',
    '_validate_filter': 'rhosocial.activerecord.backend.impl.snowflake.expression.value_types.wildcard',
}

__all__ = [
    'AllColumnsWildcard',
    'BaseExpression',
    'Optional',
    'RowCountWildcard',
    'Sequence',
    'SnowflakeAllColumnsWildcard',
    'SnowflakeIdentifierExpression',
    'SnowflakeRowCountWildcard',
    'TYPE_CHECKING',
    'Union',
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
