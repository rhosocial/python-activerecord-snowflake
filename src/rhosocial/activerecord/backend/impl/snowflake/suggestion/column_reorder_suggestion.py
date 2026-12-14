# src/rhosocial/activerecord/backend/impl/snowflake/suggestion/column_reorder_suggestion.py
"""Snowflake's column-reorder change suggestion.

Snowflake's ``ALTER TABLE`` grammar has no column-position clause:

* ``ADD [ COLUMN ] ...`` appends a column at the end of the table;
* ``ALTER | MODIFY [ COLUMN ] ...`` changes a column's type, default,
  nullability, comment or policy -- never its ordinal position;
* neither branch carries ``FIRST`` / ``AFTER`` or any equivalent placement
  keyword.

Reordering columns therefore requires rebuilding the table and copying its
rows. The request carries column names (``old_order`` / ``new_order`` /
``reordered_columns``) and the live declarations, but core has no reorder
expression node to put in an action chain, and inventing one would be inventing
SQL. A changed request is therefore refused with the rebuild route named; an
unchanged one is a plain ``satisfied/absent`` answer, not a refusal.

Evidence: the ``tableColumnAction`` production of ``ALTER TABLE``,
https://docs.snowflake.com/en/sql-reference/sql/alter-table (read 2026-11-25).
The grammar also takes one ``tableAction`` per statement, with no positional
action among them; the formatter emits one action per statement for every
dialect, so a reorder cannot ride along with other changes.
"""

from rhosocial.activerecord.backend.suggestion.definitions import (
    ChangePointFallback,
    ColumnReorderRequest,
    ColumnReorderSuggestion,
    SuggestionAnswerStatus,
    SuggestionValueState,
)
from rhosocial.activerecord.backend.suggestion.definitions.change_plan import (
    change_point_reports,
)

#: One immutable default: the request is frozen, so sharing it is safe.
_DEFAULT_COLUMN_REORDER_REQUEST = ColumnReorderRequest()

#: The mechanism kind of the route that remains; the wording stays in ``reason``.
_ALTERNATIVES = (ChangePointFallback.REBUILD,)

_REASON = (
    "Snowflake's ALTER TABLE has no column-position clause; the ordinal "
    "position cannot be changed in place, so the one route that remains is to "
    "rebuild the table with the new column order, copying its rows"
)


class SnowflakeColumnReorderSuggestionMixin:
    """Answer the column-reorder decision point as explicitly unsupported."""

    def suggest_column_reorder(
        self, request: ColumnReorderRequest = _DEFAULT_COLUMN_REORDER_REQUEST
    ) -> ColumnReorderSuggestion:
        """Refuse a real reorder; answer an empty one as no change."""
        unchanged = (
            request.old_order == request.new_order
            and not request.reordered_columns
            and request.old_fields == request.new_fields
        )
        if unchanged:
            return ColumnReorderSuggestion(
                SuggestionAnswerStatus.SATISFIED,
                SuggestionValueState.ABSENT,
                reason="the column order did not change",
                property_reports=change_point_reports(request.requested, request.requested),
            )
        return ColumnReorderSuggestion(
            SuggestionAnswerStatus.REFUSED,
            SuggestionValueState.ABSENT,
            alternatives=_ALTERNATIVES,
            reason=_REASON,
            property_reports=change_point_reports(
                request.requested, (), {item: _REASON for item in request.requested}
            ),
        )


__all__ = ["SnowflakeColumnReorderSuggestionMixin"]
