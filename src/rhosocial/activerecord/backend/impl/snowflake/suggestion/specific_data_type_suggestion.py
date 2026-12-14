# src/rhosocial/activerecord/backend/impl/snowflake/suggestion/specific_data_type_suggestion.py
"""Snowflake's answer to the backend-owned data-type table.

The table is empty because Snowflake has no type of its own to suggest for a
bare field: its own spellings (``VARIANT``, ``ARRAY``, ``TIMESTAMP_NTZ``, ...)
are carried by the framework-modelled table in :mod:`.data_type_suggestion`.
The empty table is a decision, not an omission.
"""

from __future__ import annotations

from rhosocial.activerecord.backend.suggestion.definitions import (
    SpecificDataTypeRequest,
    SpecificDataTypeSuggestion,
    data_type_answer,
)

#: One immutable default: the request is frozen, so sharing it is safe.
_DEFAULT_SPECIFIC_DATA_TYPE_REQUEST = SpecificDataTypeRequest()


class SnowflakeSpecificDataTypeSuggestionMixin:
    """Answer the extra (backend-owned) data-type table."""

    def suggest_specific_data_types(
        self,
        request: SpecificDataTypeRequest = _DEFAULT_SPECIFIC_DATA_TYPE_REQUEST,
    ) -> SpecificDataTypeSuggestion:
        """No backend-owned specific data types."""
        return data_type_answer({}, request, SpecificDataTypeSuggestion)


__all__ = ["SnowflakeSpecificDataTypeSuggestionMixin"]
