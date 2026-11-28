# rhosocial/activerecord/backend/impl/snowflake/expression/operators/__init__.py
"""Expression namespace: operators.

Snowflake operation nodes.

Public names are re-exported lazily (PEP 562): importing this package does not
import any concrete submodule, so the namespace cannot take part in an import
cycle. Each name resolves to the module that declares it and is cached on
first access."""

import importlib

# Public name -> defining module. Private names here stay reachable
# through this package but are not part of __all__.
_EXPORTS = {
    'BaseExpression': 'rhosocial.activerecord.backend.impl.snowflake.expression.operators.pivot',
    'List': 'rhosocial.activerecord.backend.impl.snowflake.expression.operators.pivot',
    'Optional': 'rhosocial.activerecord.backend.impl.snowflake.expression.operators.pivot',
    'SnowflakePivotExpression': 'rhosocial.activerecord.backend.impl.snowflake.expression.operators.pivot',
    'SnowflakeUnpivotExpression': 'rhosocial.activerecord.backend.impl.snowflake.expression.operators.pivot',
    'TYPE_CHECKING': 'rhosocial.activerecord.backend.impl.snowflake.expression.operators.pivot',
    'Union': 'rhosocial.activerecord.backend.impl.snowflake.expression.operators.pivot',
}

__all__ = [
    'BaseExpression',
    'List',
    'Optional',
    'SnowflakePivotExpression',
    'SnowflakeUnpivotExpression',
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
