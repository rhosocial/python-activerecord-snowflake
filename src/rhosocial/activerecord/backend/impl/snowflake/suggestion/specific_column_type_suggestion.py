# src/rhosocial/activerecord/backend/impl/snowflake/suggestion/specific_column_type_suggestion.py
"""Snowflake's answer to the backend-owned column-type table.

The table is empty because Snowflake offers no column class of its own: every
Python type the framework models is answered by the framework-modelled table in
:mod:`.column_type_suggestion`. The empty table is a decision, not an omission.
"""

from __future__ import annotations

from rhosocial.activerecord.backend.suggestion.definitions import (
    SpecificColumnTypeSuggestion,
)


class SnowflakeSpecificColumnTypeSuggestionMixin:
    """Answer the extra (backend-owned) column-type table."""

    def suggest_specific_column_types(self) -> SpecificColumnTypeSuggestion:
        """No backend-owned specific column types."""
        return SpecificColumnTypeSuggestion(table={})


__all__ = ["SnowflakeSpecificColumnTypeSuggestionMixin"]
