# src/rhosocial/activerecord/backend/impl/snowflake/suggestion/__init__.py
"""Snowflake's four type-suggestion answers, one module each.

Each mixin answers exactly one suggestion contract and returns the frozen
dataclasses core defines in ``backend.suggestion.definitions``; the dialect and
backend compose them as bases, so a caller still reaches the methods through
``SnowflakeDialect`` / ``SnowflakeBackend``. Keeping the answers here, out of
the capability mixins, leaves the capability modules to state *what the server
can do* while these state *what a bare Python type becomes*.
"""

from .column_type_suggestion import SnowflakeColumnTypeSuggestionMixin
from .data_adapter_suggestion import SnowflakeDataAdapterSuggestionMixin
from .extra_data_adapter_suggestion import SnowflakeExtraDataAdapterSuggestionMixin
from .substitute_type_suggestion import SnowflakeSubstituteTypeSuggestionMixin

__all__ = [
    "SnowflakeColumnTypeSuggestionMixin",
    "SnowflakeDataAdapterSuggestionMixin",
    "SnowflakeExtraDataAdapterSuggestionMixin",
    "SnowflakeSubstituteTypeSuggestionMixin",
]
