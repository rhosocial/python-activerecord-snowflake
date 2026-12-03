# src/rhosocial/activerecord/backend/impl/snowflake/suggestion/__init__.py
"""Snowflake's suggestion answers, one module each.

Each mixin returns the frozen dataclasses core defines in
``backend.suggestion.definitions``. The dialect and backend compose them as
bases, so a caller still reaches the methods through ``SnowflakeDialect`` /
``SnowflakeBackend``. Keeping the answers here, out of the capability mixins,
leaves the capability modules to state *what the server can do* while these
state which route a caller should take -- which class a Python type becomes,
or which mechanism an INSERT uses to hand the new record back.
"""

from .column_type_suggestion import SnowflakeColumnTypeSuggestionMixin
from .data_adapter_suggestion import SnowflakeDataAdapterSuggestionMixin
from .data_type_suggestion import SnowflakeDataTypeSuggestionMixin
from .dml_returning_suggestion import SnowflakeDMLReturningSuggestionMixin
from .specific_column_type_suggestion import SnowflakeSpecificColumnTypeSuggestionMixin
from .specific_data_adapter_suggestion import SnowflakeSpecificDataAdapterSuggestionMixin
from .specific_data_type_suggestion import SnowflakeSpecificDataTypeSuggestionMixin
from .substitute_type_suggestion import SnowflakeSubstituteTypeSuggestionMixin

__all__ = [
    "SnowflakeColumnTypeSuggestionMixin",
    "SnowflakeDataAdapterSuggestionMixin",
    "SnowflakeDataTypeSuggestionMixin",
    "SnowflakeDMLReturningSuggestionMixin",
    "SnowflakeSpecificColumnTypeSuggestionMixin",
    "SnowflakeSpecificDataAdapterSuggestionMixin",
    "SnowflakeSpecificDataTypeSuggestionMixin",
    "SnowflakeSubstituteTypeSuggestionMixin",
]
