# src/rhosocial/activerecord/backend/impl/snowflake/suggestion/column_type_suggestion.py
"""Snowflake's answer to the framework-modelled ``ColumnTypeSuggestionSupport`` table.

The table itself stays in :mod:`.mixins.column_type` with the evidence and the
provisional marking, because that is where it was written and read; this module
owns only the method that hands it to a caller. The import is deferred to call
time so that the mixin module -- which subclasses this one -- can be imported
without a cycle.

Nothing here chooses a column class for a field: the model layer does the
lookup. This module states which class each framework-committed Python type
means on this server, and nothing more. The backend-owned table is the sibling
module :mod:`.specific_column_type_suggestion`, whose mixin this one inherits so
that a single base still answers both halves of the contract.
"""

from __future__ import annotations

from rhosocial.activerecord.backend.suggestion.definitions import (
    ColumnTypeEntry,
    ColumnTypeRequest,
    ColumnTypeSuggestion,
    TypeFallback,
)
from rhosocial.activerecord.backend.suggestion.definitions.type_suggestion import (
    type_property_reports,
)
from .specific_column_type_suggestion import SnowflakeSpecificColumnTypeSuggestionMixin

#: One immutable default: the request is frozen, so sharing it is safe.
_DEFAULT_COLUMN_TYPE_REQUEST = ColumnTypeRequest()


class SnowflakeColumnTypeSuggestionMixin(SnowflakeSpecificColumnTypeSuggestionMixin):
    """Snowflake's column-class answers: one class per common Python type.

    The core column-type mixin was removed with the suggestion refactor, so this
    mixin is standalone and implements the ``ColumnTypeSuggestionSupport``
    contract itself. What differs from any other backend is the *answer*, not
    the question.

    No entry is answered ``None``: every framework-committed type has a column
    class here, including ``dict`` and the four sequence types. That is a real
    difference from the backends with no JSON functions at all (Firebird),
    where an entry genuinely has nowhere to go and ``None`` -- with a reason --
    is the honest answer.
    """

    def suggest_column_types(
        self, request: ColumnTypeRequest = _DEFAULT_COLUMN_TYPE_REQUEST
    ) -> ColumnTypeSuggestion:
        """Snowflake's table, one column class per common Python type.

        Every key of the framework's common types is answered with a class; a
        ``None`` entry would be an explicit refusal carrying its fallback and
        reason. The returned table is a copy, so a caller cannot corrupt what
        later lookups will read.
        """
        from ..mixins.column_type import SNOWFLAKE_COLUMN_TYPES

        entries = {}
        for python_type, column_class in SNOWFLAKE_COLUMN_TYPES.items():
            if column_class is None:
                entries[python_type] = ColumnTypeEntry.refused(
                    (TypeFallback.SUPPLY_DECLARATION, TypeFallback.TEXT_CARRIER),
                    "Snowflake has no column class for this annotation; supply "
                    "one with UseColumnType or store it as text",
                )
            else:
                entries[python_type] = ColumnTypeEntry.valued(column_class)
        reports = type_property_reports(request.requested, request.requested)
        return ColumnTypeSuggestion.from_table(entries, request, reports)


__all__ = ["SnowflakeColumnTypeSuggestionMixin"]
