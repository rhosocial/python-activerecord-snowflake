# src/rhosocial/activerecord/backend/impl/snowflake/suggestion/data_type_suggestion.py
"""Snowflake's **suggested data types**: what a bare field is declared as here.

The DDL half of the type answer, separate from :mod:`.column_type_suggestion`
for the reason that module already states: a column class says what a value can
*do*, this says what a column *is*.

Three things about this server shape the answers:

* **semi-structured storage is one type, spelled ``VARIANT``.**  ``dict`` gets
  a ``VARIANT`` column because that is the universal container for a document
  whose key set is declared nowhere; the format (JSON, Avro, ORC, Parquet) is
  chosen by the value, not by the column.
* **arrays are native, but untyped.**  ``list``/``tuple``/``set``/``frozenset``
  get Snowflake's own ``ARRAY``.  A bare ``ARRAY`` column stores ``VARIANT``
  elements and declares no element type -- the structured ``ARRAY(NUMBER)``
  form is a different declaration -- so the shared container is what a bare
  annotation becomes.
* **everything else is the recorder's own word.**  Snowflake has one byte
  string (``BINARY``), no ``INTERVAL``, and no ``UUID`` before server release
  10.2.  A time span is stored as text, because the unit is an argument to
  ``DATEDIFF`` rather than a column property.  A UUID is a 36-character string
  below 10.2, and the native ``UUID`` type of 10.2+ is declared with
  :class:`SnowflakeUuidType` (or ``UseSqlType``) rather than suggested here:
  a suggestion has to render on every server version this dialect can describe,
  and a version-gated word does not.

Three families carry a parameter a bare annotation does not say: ``Vector``
needs a dimension, ``Range`` / ``Multirange`` need an element type, and a
``BitString`` needs a width.  A suggestion may not invent any of them, so the
**text carrier** the neutral adapter already writes is named for each.  A field
that wants the server's native type declares it with ``UseSqlType``; the
alternative, answering ``None``, would take the table away from the caller,
which is not what a suggestion is for.

The table itself stays in :mod:`.mixins.data_type_suggestions` with its
per-entry evidence, next to the compatibility aggregate that the dialect still
uses as a base; the import is deferred to call time so no cycle forms.

Each call returns a **fresh dict** whose values are that module's read-only
templates; the derivation binds a dialect on a copy of the single entry it uses.
"""

from __future__ import annotations

from rhosocial.activerecord.backend.suggestion.definitions import (
    DataTypeEntry,
    DataTypeRequest,
    DataTypeSuggestion,
    TypeFallback,
    data_type_answer,
)
from rhosocial.activerecord.backend.suggestion.definitions.type_suggestion import (
    type_property_reports,
)

#: One immutable default: the request is frozen, so sharing it is safe.
_DEFAULT_DATA_TYPE_REQUEST = DataTypeRequest()


class SnowflakeDataTypeSuggestionMixin:
    """Snowflake's answer to "what declaration does a bare field get here"."""

    def suggest_data_types(
        self, request: DataTypeRequest = _DEFAULT_DATA_TYPE_REQUEST
    ) -> DataTypeSuggestion:
        """Snowflake's declaration for each framework-modelled Python type."""
        from ..mixins.data_type_suggestions import SNOWFLAKE_DATA_TYPE_SUGGESTIONS

        entries = {}
        for python_type, data_type in SNOWFLAKE_DATA_TYPE_SUGGESTIONS.items():
            if data_type is None:
                entries[python_type] = DataTypeEntry.refused(
                    (TypeFallback.SUPPLY_DECLARATION,),
                    "Snowflake suggests no declaration for this annotation; "
                    "supply one with UseSqlType",
                )
            else:
                entries[python_type] = DataTypeEntry.valued(data_type)
        reports = type_property_reports(request.requested, request.requested)
        return data_type_answer(entries, request, DataTypeSuggestion, reports)


__all__ = ["SnowflakeDataTypeSuggestionMixin"]
