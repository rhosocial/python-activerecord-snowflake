# src/rhosocial/activerecord/backend/impl/snowflake/mixins/column_reorder_suggestion.py
"""Compatibility import path for :mod:`..suggestion.column_reorder_suggestion`.

The answer moved into the fixed suggestion namespace; this module keeps the old
import path working and declares **no method** of its own.
"""

from ..suggestion.column_reorder_suggestion import SnowflakeColumnReorderSuggestionMixin

__all__ = ["SnowflakeColumnReorderSuggestionMixin"]
