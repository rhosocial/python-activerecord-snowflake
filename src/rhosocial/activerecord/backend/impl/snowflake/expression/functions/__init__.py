# rhosocial/activerecord/backend/impl/snowflake/expression/functions/__init__.py
"""Expression namespace: functions.

Snowflake function-like expression nodes.

Public names are re-exported lazily (PEP 562): importing this package does not
import any concrete submodule, so the namespace cannot take part in an import
cycle. Each name resolves to the module that declares it and is cached on
first access."""

import importlib

# Public name -> defining module. Private names here stay reachable
# through this package but are not part of __all__.
_EXPORTS = {
    'BaseExpression': 'rhosocial.activerecord.backend.impl.snowflake.expression.functions.sample',
    'Enum': 'rhosocial.activerecord.backend.impl.snowflake.expression.functions.sample',
    'Optional': 'rhosocial.activerecord.backend.impl.snowflake.expression.functions.sample',
    'SnowflakeSampleExpression': 'rhosocial.activerecord.backend.impl.snowflake.expression.functions.sample',
    'SnowflakeSampleForm': 'rhosocial.activerecord.backend.impl.snowflake.expression.functions.sample',
    'SnowflakeSamplingMethod': 'rhosocial.activerecord.backend.impl.snowflake.expression.functions.sample',
    'SnowflakeVariantCastExpression': 'rhosocial.activerecord.backend.impl.snowflake.expression.functions.variant',
    'SnowflakeVariantPathAccessExpression': 'rhosocial.activerecord.backend.impl.snowflake.expression.functions.variant',
    'TYPE_CHECKING': 'rhosocial.activerecord.backend.impl.snowflake.expression.functions.sample',
    'Union': 'rhosocial.activerecord.backend.impl.snowflake.expression.functions.sample',
    'as_member': 'rhosocial.activerecord.backend.impl.snowflake.expression.functions.sample',
}

__all__ = [
    'BaseExpression',
    'Enum',
    'Optional',
    'SnowflakeSampleExpression',
    'SnowflakeSampleForm',
    'SnowflakeSamplingMethod',
    'SnowflakeVariantCastExpression',
    'SnowflakeVariantPathAccessExpression',
    'TYPE_CHECKING',
    'Union',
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
