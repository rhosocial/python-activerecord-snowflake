# src/rhosocial/activerecord/backend/impl/snowflake/mixins/partition_drop_suggestion.py
"""Compatibility import path for :mod:`..suggestion.partition_drop_suggestion`.

The answer moved into the fixed suggestion namespace; this module keeps the old
import path working and declares **no method** of its own.
"""

from ..suggestion.partition_drop_suggestion import SnowflakePartitionDropSuggestionMixin

__all__ = ["SnowflakePartitionDropSuggestionMixin"]
