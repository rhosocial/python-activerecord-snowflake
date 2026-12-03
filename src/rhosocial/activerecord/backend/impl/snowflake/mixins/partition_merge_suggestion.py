# src/rhosocial/activerecord/backend/impl/snowflake/mixins/partition_merge_suggestion.py
"""Compatibility import path for :mod:`..suggestion.partition_merge_suggestion`.

The answer moved into the fixed suggestion namespace; this module keeps the old
import path working and declares **no method** of its own.
"""

from ..suggestion.partition_merge_suggestion import SnowflakePartitionMergeSuggestionMixin

__all__ = ["SnowflakePartitionMergeSuggestionMixin"]
