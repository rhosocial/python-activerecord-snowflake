# src/rhosocial/activerecord/backend/impl/snowflake/mixins/table_constraint_change_suggestion.py
"""Compatibility import path for :mod:`..suggestion.table_constraint_change_suggestion`.

The answer moved into the fixed suggestion namespace; this module keeps the old
import path working and declares **no method** of its own.
"""

from ..suggestion.table_constraint_change_suggestion import SnowflakeTableConstraintChangeSuggestionMixin

__all__ = ["SnowflakeTableConstraintChangeSuggestionMixin"]
