# src/rhosocial/activerecord/backend/impl/snowflake/suggestion/column_reorder_suggestion.py
"""Snowflake's column-reorder change suggestion.

Snowflake's ``ALTER TABLE`` grammar has no column-position clause:

* ``ADD [ COLUMN ] ...`` appends a column at the end of the table;
* ``ALTER | MODIFY [ COLUMN ] ...`` changes a column's type, default,
  nullability, comment or policy -- never its ordinal position;
* neither branch carries ``FIRST`` / ``AFTER`` or any equivalent placement
  keyword.

Reordering columns therefore requires rebuilding the table and copying its
rows. The frozen decision point cannot describe that chain: it carries column
*names* (``old_order`` / ``new_order`` / ``reordered_columns``) but no column
types, so even a ``CREATE TABLE`` node cannot be built from it. Core has no
reorder expression node to put in an action chain, and inventing one would be
inventing SQL. The explicit ``False`` state is returned instead of ``None`` so
a caller can report the gap as "unsupported" rather than "nothing to do".

Evidence: the ``tableColumnAction`` production of ``ALTER TABLE``,
https://docs.snowflake.com/en/sql-reference/sql/alter-table (read 2026-11-25).
The grammar also takes one ``tableAction`` per statement, with no positional
action among them; the formatter emits one action per statement for every
dialect, so a reorder cannot ride along with other changes.
"""

from dataclasses import replace

from rhosocial.activerecord.backend.suggestion.definitions import (
    ChangePointFallback,
    ColumnReorderSuggestion,
    suggestion_property_reports,
)

#: The point fields this answer reads to describe the refused request.
_REQUESTED = ("table_name", "old_fields", "new_fields")

#: The mechanism kind of the route that remains; the wording stays in ``reason``.
_ALTERNATIVES = (ChangePointFallback.REBUILD,)

_REASON = (
    "Snowflake's ALTER TABLE has no column-position clause; the ordinal "
    "position cannot be changed in place, so the one route that remains is to "
    "rebuild the table with the new column order, copying its rows"
)


def _refusal(point: ColumnReorderSuggestion, reason: str) -> ColumnReorderSuggestion:
    """Return ``point`` refused, explaining why and what remains possible."""
    reports = suggestion_property_reports(_REQUESTED, (), {name: reason for name in _REQUESTED})
    return replace(
        point,
        operations=False,
        alternatives=_ALTERNATIVES,
        reason=reason,
        property_reports=reports,
    )


class SnowflakeColumnReorderSuggestionMixin:
    """Answer the column-reorder decision point as explicitly unsupported."""

    def suggest_column_reorder(self, point: ColumnReorderSuggestion) -> ColumnReorderSuggestion:
        """Return ``point`` with ``operations=False`` (unaddressable).

        ``dataclasses.replace`` keeps the table name and the two column orders
        on the answer, so the caller sees exactly which request was refused.
        The refusal names the alternative route and reports every point field
        this answer read. No expression instances are constructed and no SQL
        is rendered.
        """
        return _refusal(point, _REASON)


__all__ = ["SnowflakeColumnReorderSuggestionMixin"]
