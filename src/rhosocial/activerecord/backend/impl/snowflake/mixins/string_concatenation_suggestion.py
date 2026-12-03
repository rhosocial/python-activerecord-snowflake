# src/rhosocial/activerecord/backend/impl/snowflake/mixins/string_concatenation_suggestion.py
"""Compatibility import path for :mod:`..suggestion.string_concatenation_suggestion`.

The answer moved into the fixed suggestion namespace; this module keeps the old
import path working and declares **no method** of its own.
"""

from ..suggestion.string_concatenation_suggestion import SnowflakeStringConcatenationSuggestionMixin

__all__ = ["SnowflakeStringConcatenationSuggestionMixin"]
