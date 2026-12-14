# src/rhosocial/activerecord/backend/impl/snowflake/suggestion/specific_data_adapter_suggestion.py
"""Snowflake's answer to the extra (backend-owned) adapter table.

Snowflake registers adapters for its own value classes, but none of them carries
a *default* suggestion: the registry entry says the adapter exists, not that a
bare field of that type should use it. The table is therefore empty, and the
empty table is a decision, not an omission.
"""

from __future__ import annotations

from rhosocial.activerecord.backend.suggestion.definitions import (
    SpecificDataAdapterRequest,
    SpecificDataAdapterSuggestion,
    data_adapter_answer,
)

#: One immutable default: the request is frozen, so sharing it is safe.
_DEFAULT_SPECIFIC_DATA_ADAPTER_REQUEST = SpecificDataAdapterRequest()


class SnowflakeSpecificDataAdapterSuggestionMixin:
    """Answer the backend-owned adapter table."""

    def suggest_specific_data_adapters(
        self,
        request: SpecificDataAdapterRequest = _DEFAULT_SPECIFIC_DATA_ADAPTER_REQUEST,
    ) -> SpecificDataAdapterSuggestion:
        """No backend-owned extra adapter types."""
        return data_adapter_answer({}, request, SpecificDataAdapterSuggestion)


__all__ = ["SnowflakeSpecificDataAdapterSuggestionMixin"]
