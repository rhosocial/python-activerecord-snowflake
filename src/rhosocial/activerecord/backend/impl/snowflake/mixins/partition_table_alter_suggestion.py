# src/rhosocial/activerecord/backend/impl/snowflake/mixins/partition_table_alter_suggestion.py
"""Compatibility import path for :mod:`..suggestion.partition_table_alter_suggestion`.

The answer moved into the fixed suggestion namespace; this module keeps the old
import path working and declares **no method** of its own.
"""

from ..suggestion.partition_table_alter_suggestion import SnowflakePartitionTableAlterSuggestionMixin

__all__ = ["SnowflakePartitionTableAlterSuggestionMixin"]
