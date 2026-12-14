# src/rhosocial/activerecord/backend/impl/snowflake/suggestion/table_index_change_suggestion.py
"""Snowflake's table-index-change change suggestion.

Snowflake has no plain ``CREATE INDEX`` / ``DROP INDEX`` for ordinary tables.
Its only index DDL belongs to hybrid tables::

    CREATE [ OR REPLACE ] INDEX [ IF NOT EXISTS ] <name> ON <table> ( <cols> )
    DROP INDEX [ IF EXISTS ] <table>.<index_name>

Hybrid tables are a different table kind that this backend does not model.
Every index probe answers ``False`` (``supports_create_index``,
``supports_drop_index``, ``supports_indexes``, ``supports_alter_table_index_actions``,
...), the plain index statements and ALTER TABLE index actions refuse by name,
and no hybrid-table node or formatter exists to reuse. A changed request is
therefore refused with the rebuild route named; an unchanged one is a plain
``satisfied/absent`` answer, not a refusal.

Evidence: https://docs.snowflake.com/en/sql-reference/sql/create-index,
https://docs.snowflake.com/en/sql-reference/sql/drop-index and
https://docs.snowflake.com/en/sql-reference/sql/create-hybrid-table
(fetched 2026-11-25); pinned by
``tests/.../feature/backend/ddl/test_snowflake_index_capabilities.py``.
"""

from rhosocial.activerecord.backend.suggestion.definitions import (
    ChangePointFallback,
    SuggestionAnswerStatus,
    SuggestionValueState,
    TableIndexChangeRequest,
    TableIndexChangeSuggestion,
)
from rhosocial.activerecord.backend.suggestion.definitions.change_plan import (
    change_point_reports,
)

#: One immutable default: the request is frozen, so sharing it is safe.
_DEFAULT_TABLE_INDEX_CHANGE_REQUEST = TableIndexChangeRequest()

#: The mechanism kind of the route that remains; the wording stays in ``reason``.
_ALTERNATIVES = (ChangePointFallback.REBUILD,)

_REASON = (
    "Snowflake has no plain CREATE/DROP INDEX for ordinary tables; index DDL "
    "exists only for hybrid tables, which this backend does not model, so the "
    "one route that remains is to recreate the table as a hybrid table"
)


class SnowflakeTableIndexChangeSuggestionMixin:
    """Answer the table-index-change decision point as unsupported."""

    def suggest_table_index_change(
        self,
        request: TableIndexChangeRequest = _DEFAULT_TABLE_INDEX_CHANGE_REQUEST,
    ) -> TableIndexChangeSuggestion:
        """Refuse a real index change; answer an empty one as no change."""
        unchanged = not (
            request.old_indexes
            or request.new_indexes
            or request.old_index_declarations
            or request.new_index_declarations
        )
        if unchanged:
            return TableIndexChangeSuggestion(
                SuggestionAnswerStatus.SATISFIED,
                SuggestionValueState.ABSENT,
                reason="the table's indexes did not change",
                property_reports=change_point_reports(request.requested, request.requested),
            )
        return TableIndexChangeSuggestion(
            SuggestionAnswerStatus.REFUSED,
            SuggestionValueState.ABSENT,
            alternatives=_ALTERNATIVES,
            reason=_REASON,
            property_reports=change_point_reports(
                request.requested, (), {item: _REASON for item in request.requested}
            ),
        )


__all__ = ["SnowflakeTableIndexChangeSuggestionMixin"]
