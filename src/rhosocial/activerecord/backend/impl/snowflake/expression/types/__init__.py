# src/rhosocial/activerecord/backend/impl/snowflake/expression/types/__init__.py
"""Expression namespace: types.

Snowflake data-type nodes.

Public names are re-exported lazily (PEP 562): importing this package does not
import any concrete submodule, so the namespace cannot take part in an import
cycle. Each name resolves to the module that declares it and is cached on
first access.
"""

import importlib

_EXPORTS = {
    'SnowflakeArrayType': 'types',
    'SnowflakeBinaryType': 'types',
    'SnowflakeBooleanType': 'types',
    'SnowflakeDateType': 'types',
    'SnowflakeFloatType': 'types',
    'SnowflakeGeographyType': 'types',
    'SnowflakeGeometryType': 'types',
    'SnowflakeNumberType': 'types',
    'SnowflakeObjectType': 'types',
    'SnowflakeTimeType': 'types',
    'SnowflakeTimestampLtzType': 'types',
    'SnowflakeTimestampNtzType': 'types',
    'SnowflakeTimestampTzType': 'types',
    'SnowflakeUserDefinedType': 'types',
    'SnowflakeUuidType': 'types',
    'SnowflakeVarcharType': 'types',
    'SnowflakeVariantType': 'types',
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
