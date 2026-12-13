# src/rhosocial/activerecord/backend/impl/snowflake/mixins/create_table_layout_suggestion.py
"""Compatibility import path for :mod:`..suggestion.create_table_layout_suggestion`.

The answer moved into the fixed suggestion namespace; this module keeps the old
import path working and declares **no method** of its own.
"""

from ..suggestion.create_table_layout_suggestion import SnowflakeCreateTableLayoutSuggestionMixin

__all__ = ["SnowflakeCreateTableLayoutSuggestionMixin"]
