# src/rhosocial/activerecord/backend/impl/snowflake/suggestion/__init__.py
"""Snowflake's seven type-suggestion answers, one module each.

Each mixin answers exactly one half of a suggestion contract -- the
framework-modelled table and the backend-owned table are separate modules --
and returns the frozen dataclasses core defines in
``backend.suggestion.definitions``. The dialect and backend compose them as
bases, so a caller still reaches the methods through ``SnowflakeDialect`` /
``SnowflakeBackend``. Keeping the answers here, out of the capability mixins,
leaves the capability modules to state *what the server can do* while these
state *what a bare Python type becomes*.
"""

from .column_type_suggestion import SnowflakeColumnTypeSuggestionMixin
from .data_adapter_suggestion import SnowflakeDataAdapterSuggestionMixin
from .data_type_suggestion import SnowflakeDataTypeSuggestionMixin
from .specific_column_type_suggestion import SnowflakeSpecificColumnTypeSuggestionMixin
from .specific_data_adapter_suggestion import SnowflakeSpecificDataAdapterSuggestionMixin
from .specific_data_type_suggestion import SnowflakeSpecificDataTypeSuggestionMixin
from .substitute_type_suggestion import SnowflakeSubstituteTypeSuggestionMixin

__all__ = [
    "SnowflakeColumnTypeSuggestionMixin",
    "SnowflakeDataAdapterSuggestionMixin",
    "SnowflakeDataTypeSuggestionMixin",
    "SnowflakeSpecificColumnTypeSuggestionMixin",
    "SnowflakeSpecificDataAdapterSuggestionMixin",
    "SnowflakeSpecificDataTypeSuggestionMixin",
    "SnowflakeSubstituteTypeSuggestionMixin",
]
