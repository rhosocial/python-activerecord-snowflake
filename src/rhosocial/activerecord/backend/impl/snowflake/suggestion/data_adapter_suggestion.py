# src/rhosocial/activerecord/backend/impl/snowflake/suggestion/data_adapter_suggestion.py
"""Snowflake's answer to ``DataAdapterSuggestionSupport``.

The backend carries the adapter registry; this module carries only the table of
which Python types need conversion and what driver representation each one is
bound as. Types the driver accepts natively (``str``, ``int``, ``float``,
``bytes``) are absent: their absence is the "pass through untouched" answer.
"""

from __future__ import annotations

import logging
from datetime import date, datetime, time
from decimal import Decimal
from enum import Enum
from typing import Dict, Type
from uuid import UUID

from rhosocial.activerecord.backend.adapters.network import IPAddress
from rhosocial.activerecord.backend.suggestion.definitions import (
    DataAdapterEntry,
    DataAdapterRequest,
    DataAdapterSuggestion,
    TypeFallback,
    data_adapter_answer,
)
from rhosocial.activerecord.backend.suggestion.definitions.type_suggestion import (
    type_property_reports,
)

#: One immutable default: the request is frozen, so sharing it is safe.
_DEFAULT_DATA_ADAPTER_REQUEST = DataAdapterRequest()


class SnowflakeDataAdapterSuggestionMixin:
    """Adapter suggestions for the framework-modelled Python types."""

    def suggest_data_adapters(
        self, request: DataAdapterRequest = _DEFAULT_DATA_ADAPTER_REQUEST
    ) -> DataAdapterSuggestion:
        """Provide default type adapter suggestions for Snowflake.

        Maps Python types to their Snowflake-compatible driver representations
        by retrieving registered adapters from the adapter_registry.
        Types that are natively compatible (str, int, float) are omitted.
        """
        suggestions: Dict[Type, DataAdapterEntry] = {}

        type_mappings = [
            (bool, int),
            (datetime, str),
            (date, str),
            (time, str),
            (Decimal, float),
            (UUID, str),
            (dict, str),
            (list, str),
            (Enum, str),
            (IPAddress, str),
        ]

        for py_type, db_type in type_mappings:
            adapter = self.adapter_registry.get_adapter(py_type, db_type)
            if adapter:
                suggestions[py_type] = DataAdapterEntry.valued(adapter, db_type)
            else:
                self.log(
                    logging.DEBUG,
                    f"No adapter found for ({py_type.__name__}, {db_type.__name__}). ",
                )
                suggestions[py_type] = DataAdapterEntry.refused(
                    (TypeFallback.SUPPLY_DECLARATION, TypeFallback.NATIVE_PASSTHROUGH),
                    f"no adapter is registered for ({py_type.__name__}, "
                    f"{db_type.__name__}); declare one with UseAdapter or let "
                    "the driver bind it natively",
                )

        reports = type_property_reports(request.requested, request.requested)
        return data_adapter_answer(suggestions, request, DataAdapterSuggestion, reports)


__all__ = ["SnowflakeDataAdapterSuggestionMixin"]
