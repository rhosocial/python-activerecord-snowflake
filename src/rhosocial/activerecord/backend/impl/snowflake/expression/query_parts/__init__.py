# rhosocial/activerecord/backend/impl/snowflake/expression/query_parts/__init__.py
"""Expression namespace: query_parts.

Snowflake query-clause nodes.

Public names are re-exported lazily (PEP 562): importing this package does not
import any concrete submodule, so the namespace cannot take part in an import
cycle. Each name resolves to the module that declares it and is cached on
first access."""

import importlib

# Public name -> defining module. Private names here stay reachable
# through this package but are not part of __all__.
_EXPORTS = {
    'BaseExpression': 'rhosocial.activerecord.backend.impl.snowflake.expression.query_parts.partition',
    'Sequence': 'rhosocial.activerecord.backend.impl.snowflake.expression.query_parts.partition',
    'SnowflakeAlterTableClusteringStatement': 'rhosocial.activerecord.backend.impl.snowflake.expression.query_parts.partition',
    'SnowflakeClusterByClause': 'rhosocial.activerecord.backend.impl.snowflake.expression.query_parts.partition',
    'SnowflakeExternalPartitionClause': 'rhosocial.activerecord.backend.impl.snowflake.expression.query_parts.partition',
    'TYPE_CHECKING': 'rhosocial.activerecord.backend.impl.snowflake.expression.query_parts.partition',
}

__all__ = [
    'BaseExpression',
    'Sequence',
    'SnowflakeAlterTableClusteringStatement',
    'SnowflakeClusterByClause',
    'SnowflakeExternalPartitionClause',
    'TYPE_CHECKING',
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
