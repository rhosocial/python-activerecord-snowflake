# rhosocial/activerecord/backend/impl/snowflake/expression/statements/__init__.py
"""Expression namespace: statements.

Snowflake statement nodes.

Public names are re-exported lazily (PEP 562): importing this package does not
import any concrete submodule, so the namespace cannot take part in an import
cycle. Each name resolves to the module that declares it and is cached on
first access."""

import importlib

# Public name -> defining module. Private names here stay reachable
# through this package but are not part of __all__.
_EXPORTS = {
    'AliasableMixin': 'rhosocial.activerecord.backend.impl.snowflake.expression.statements.sequence',
    'CreateDatabaseStatement': 'rhosocial.activerecord.backend.impl.snowflake.expression.statements.database',
    'CreateTableOptions': 'rhosocial.activerecord.backend.impl.snowflake.expression.statements.table_options',
    'Database': 'rhosocial.activerecord.backend.impl.snowflake.expression.statements.database',
    'InsertStatement': 'rhosocial.activerecord.backend.impl.snowflake.expression.statements.dml',
    'Optional': 'rhosocial.activerecord.backend.impl.snowflake.expression.statements.database',
    'SQLValue': 'rhosocial.activerecord.backend.impl.snowflake.expression.statements.sequence',
    'SnowflakeCreateDatabaseExpression': 'rhosocial.activerecord.backend.impl.snowflake.expression.statements.database',
    'SnowflakeCreateTableOptions': 'rhosocial.activerecord.backend.impl.snowflake.expression.statements.table_options',
    'SnowflakeInsertExpression': 'rhosocial.activerecord.backend.impl.snowflake.expression.statements.dml',
    'SnowflakeNextvalExpression': 'rhosocial.activerecord.backend.impl.snowflake.expression.statements.sequence',
    'TYPE_CHECKING': 'rhosocial.activerecord.backend.impl.snowflake.expression.statements.database',
    'TableCommentClause': 'rhosocial.activerecord.backend.impl.snowflake.expression.statements.table_options',
}

__all__ = [
    'AliasableMixin',
    'CreateDatabaseStatement',
    'CreateTableOptions',
    'Database',
    'InsertStatement',
    'Optional',
    'SQLValue',
    'SnowflakeCreateDatabaseExpression',
    'SnowflakeCreateTableOptions',
    'SnowflakeInsertExpression',
    'SnowflakeNextvalExpression',
    'TYPE_CHECKING',
    'TableCommentClause',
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
