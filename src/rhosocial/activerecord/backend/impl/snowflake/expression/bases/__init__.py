# rhosocial/activerecord/backend/impl/snowflake/expression/bases/__init__.py
"""Expression namespace: bases.

Infrastructure helpers; no concrete expression node lives here.

Public names are re-exported lazily (PEP 562): importing this package does not
import any concrete submodule, so the namespace cannot take part in an import
cycle. Each name resolves to the module that declares it and is cached on
first access."""

import importlib

# Public name -> defining module. Private names here stay reachable
# through this package but are not part of __all__.
_EXPORTS = {
    'Any': 'rhosocial.activerecord.backend.impl.snowflake.expression.bases.coercion',
    'Enum': 'rhosocial.activerecord.backend.impl.snowflake.expression.bases.coercion',
    'Optional': 'rhosocial.activerecord.backend.impl.snowflake.expression.bases.coercion',
    'Type': 'rhosocial.activerecord.backend.impl.snowflake.expression.bases.coercion',
    'TypeVar': 'rhosocial.activerecord.backend.impl.snowflake.expression.bases.coercion',
    '_Member': 'rhosocial.activerecord.backend.impl.snowflake.expression.bases.coercion',
    'as_member': 'rhosocial.activerecord.backend.impl.snowflake.expression.bases.coercion',
}

__all__ = [
    'Any',
    'Enum',
    'Optional',
    'Type',
    'TypeVar',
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
