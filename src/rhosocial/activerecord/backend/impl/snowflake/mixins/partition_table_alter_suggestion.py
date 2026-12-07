# src/rhosocial/activerecord/backend/impl/snowflake/mixins/partition_table_alter_suggestion.py
"""Compatibility re-export: the answer lives in ``suggestion``.

The remove-partitioning mixin moved to
``suggestion/partition_remove_partitioning_suggestion.py`` so the
implementations sit in the fixed suggestion namespace. This module declares no
method of its own; it only keeps the old import path working.
"""

from ..suggestion.partition_remove_partitioning_suggestion import (
    SnowflakePartitionRemovePartitioningSuggestionMixin,
)

#: The historical name of the same class; the operation it answers was renamed.
SnowflakePartitionTableAlterSuggestionMixin = (
    SnowflakePartitionRemovePartitioningSuggestionMixin
)

__all__ = [
    "SnowflakePartitionRemovePartitioningSuggestionMixin",
    "SnowflakePartitionTableAlterSuggestionMixin",
]
