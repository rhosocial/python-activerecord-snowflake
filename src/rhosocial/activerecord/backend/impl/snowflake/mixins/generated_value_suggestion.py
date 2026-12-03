# src/rhosocial/activerecord/backend/impl/snowflake/mixins/generated_value_suggestion.py
"""Compatibility import path for :mod:`..suggestion.generated_value_suggestion`.

The answer moved into the fixed suggestion namespace; this module keeps the old
import path working and declares **no method** of its own.
"""

from ..suggestion.generated_value_suggestion import SnowflakeGeneratedValueSuggestionMixin

__all__ = ["SnowflakeGeneratedValueSuggestionMixin"]
