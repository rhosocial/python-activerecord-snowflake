# src/rhosocial/activerecord/backend/impl/snowflake/suggestion/specific_column_type_suggestion.py
"""Snowflake's answer to the backend-owned column-type table.

The table is empty because Snowflake offers no column class of its own: every
Python type the framework models is answered by the framework-modelled table in
:mod:`.column_type_suggestion`. The empty table is a decision, not an omission.
"""

from __future__ import annotations

from rhosocial.activerecord.backend.suggestion.definitions import (
    SpecificColumnTypeRequest,
    SpecificColumnTypeSuggestion,
)

#: One immutable default: the request is frozen, so sharing it is safe.
_DEFAULT_SPECIFIC_COLUMN_TYPE_REQUEST = SpecificColumnTypeRequest()


class SnowflakeSpecificColumnTypeSuggestionMixin:
    """Answer the extra (backend-owned) column-type table."""

    def suggest_specific_column_types(
        self,
        request: SpecificColumnTypeRequest = _DEFAULT_SPECIFIC_COLUMN_TYPE_REQUEST,
    ) -> SpecificColumnTypeSuggestion:
        """No backend-owned specific column types."""
        return SpecificColumnTypeSuggestion.from_table({}, request)


__all__ = ["SnowflakeSpecificColumnTypeSuggestionMixin"]
