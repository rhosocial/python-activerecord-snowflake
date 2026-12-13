# src/rhosocial/activerecord/backend/impl/snowflake/mixins/partition_scheme_change_suggestion.py
"""Compatibility import path for :mod:`..suggestion.partition_scheme_change_suggestion`.

The answer moved into the fixed suggestion namespace; this module keeps the old
import path working and declares **no method** of its own.
"""

from ..suggestion.partition_scheme_change_suggestion import SnowflakePartitionSchemeChangeSuggestionMixin

__all__ = ["SnowflakePartitionSchemeChangeSuggestionMixin"]
