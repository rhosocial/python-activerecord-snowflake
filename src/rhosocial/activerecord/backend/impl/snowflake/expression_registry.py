# src/rhosocial/activerecord/backend/impl/snowflake/expression_registry.py
"""Snowflake's expression table: core's kinds merged with Snowflake's own.

``SNOWFLAKE_EXPRESSIONS`` is the mapping this backend's expression package
declares. The published table is the merge of core's mapping and that one --
never a sibling backend's, and no dialect takes part.

Both mappings are data (``kind -> fully qualified class name``); resolution
imports a class only when an artifact names its kind.
"""

from rhosocial.activerecord.backend.expression_registry import (
    CORE_EXPRESSIONS,
    ExpressionRegistry,
    collect_expressions,
    merge_expressions,
)

#: The kinds Snowflake's own expression package declares.
SNOWFLAKE_EXPRESSIONS = collect_expressions(
    "rhosocial.activerecord.backend.impl.snowflake.expression"
)

#: Snowflake's table: core's kinds plus Snowflake's own, frozen.
SNOWFLAKE_EXPRESSION_REGISTRY = ExpressionRegistry(
    merge_expressions(CORE_EXPRESSIONS, SNOWFLAKE_EXPRESSIONS)
).freeze()

__all__ = ["SNOWFLAKE_EXPRESSIONS", "SNOWFLAKE_EXPRESSION_REGISTRY"]
