# src/rhosocial/activerecord/backend/impl/snowflake/suggestion/specific_data_adapter_suggestion.py
"""Snowflake's answer to the extra (backend-owned) adapter table.

Snowflake registers adapters for its own value classes, but none of them carries
a *default* suggestion: the registry entry says the adapter exists, not that a
bare field of that type should use it. The table is therefore empty, and the
empty table is a decision, not an omission.
"""

from __future__ import annotations

from rhosocial.activerecord.backend.suggestion.definitions import (
    SpecificDataAdapterSuggestion,
)


class SnowflakeSpecificDataAdapterSuggestionMixin:
    """Answer the backend-owned adapter table."""

    def suggest_specific_data_adapters(self) -> SpecificDataAdapterSuggestion:
        """No backend-owned extra adapter types."""
        return SpecificDataAdapterSuggestion(table={})


__all__ = ["SnowflakeSpecificDataAdapterSuggestionMixin"]
