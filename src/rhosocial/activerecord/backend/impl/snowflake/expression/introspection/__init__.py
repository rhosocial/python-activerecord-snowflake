# src/rhosocial/activerecord/backend/impl/snowflake/expression/introspection/__init__.py
"""Expression namespace: introspection.

Snowflake catalog/server introspection nodes.

Public names are re-exported lazily (PEP 562): importing this package does not
import any concrete submodule, so the namespace cannot take part in an import
cycle. Each name resolves to the module that declares it and is cached on
first access.
"""

import importlib

_EXPORTS = {
    'SnowflakeDatabaseListQueryStatement': 'introspection',
    'SnowflakeFileFormatListQueryStatement': 'introspection',
    'SnowflakeFunctionListQueryStatement': 'introspection',
    'SnowflakeObjectExistsQueryStatement': 'introspection',
    'SnowflakePipeListQueryStatement': 'introspection',
    'SnowflakeProcedureListQueryStatement': 'introspection',
    'SnowflakeSchemaListQueryStatement': 'introspection',
    'SnowflakeSequenceListQueryStatement': 'introspection',
    'SnowflakeShowObjectType': 'show',
    'SnowflakeShowScope': 'show',
    'SnowflakeShowStatement': 'show',
    'SnowflakeStageListQueryStatement': 'introspection',
    'SnowflakeStreamListQueryStatement': 'introspection',
    'SnowflakeTableStateQueryStatement': 'introspection',
    'SnowflakeTableStorageMetricsQueryStatement': 'introspection',
    'SnowflakeTaskListQueryStatement': 'introspection',
    'SnowflakeWarehouseListQueryStatement': 'introspection',
}
_CACHE = {}
_MISSING = object()


def __getattr__(name):
    """Resolve a public name from this namespace's modules, lazily."""
    module_name = _EXPORTS.get(name)
    if module_name is None:
        raise AttributeError("module %r has no attribute %r" % (__name__, name))
    if name in _CACHE:
        return _CACHE[name]
    module = importlib.import_module("." + module_name, __name__)
    value = vars(module).get(name, _MISSING)
    if value is _MISSING:
        resolver = vars(module).get("__getattr__")
        if resolver is None:
            raise AttributeError("module %r has no attribute %r" % (__name__, name))
        value = resolver(name)
    _CACHE[name] = value
    return value
