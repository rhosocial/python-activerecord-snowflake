# src/rhosocial/activerecord/backend/impl/snowflake/suggestion/create_table_layout_suggestion.py
"""Snowflake's CREATE TABLE layout suggestion.

Snowflake renders a table comment inline in ``CREATE TABLE`` (``COMMENT =
'text'``) but has no inline index definitions -- indexes are standalone
``CREATE INDEX`` statements. A single statement therefore cannot carry both
optional clauses, so the layout is ``SPLIT`` with ``inline_index=False`` and
``inline_comment=True``. The answer is assembled from the dialect's own
capability probes rather than hardcoded, so it stays honest if a probe changes.
"""

from rhosocial.activerecord.backend.suggestion.definitions import (
    CreateTableLayoutProperty,
    CreateTableLayoutRequest,
    CreateTableLayoutStrategy,
    CreateTableLayoutSuggestion,
    SuggestionAnswerStatus,
    SuggestionValueState,
    suggestion_property_reports,
)

#: One immutable default: the request is frozen, so sharing it is safe.
_DEFAULT_CREATE_TABLE_LAYOUT_REQUEST = CreateTableLayoutRequest()


class SnowflakeCreateTableLayoutSuggestionMixin:
    """Assemble Snowflake's CREATE TABLE layout from its capability probes.

    Deliberately a plain class, like the other Snowflake suggestion mixins: the
    dialect satisfies the protocol structurally, so no protocol subclass can
    intercept ``super().__init__()``.
    """

    def suggest_create_table_layout(
        self,
        request: CreateTableLayoutRequest = _DEFAULT_CREATE_TABLE_LAYOUT_REQUEST,
    ) -> CreateTableLayoutSuggestion:
        inline_index = self.supports_inline_index()
        inline_comment = self.supports_table_comment()
        reports = suggestion_property_reports(
            [property_.value for property_ in request.requested],
            [
                name
                for name, available in (
                    (CreateTableLayoutProperty.INLINE_INDEX.value, inline_index),
                    (CreateTableLayoutProperty.INLINE_COMMENT.value, inline_comment),
                )
                if available
            ],
            {
                CreateTableLayoutProperty.INLINE_INDEX.value: (
                    "Snowflake has no inline index definition in CREATE TABLE; "
                    "indexes are separate statements"
                ),
                CreateTableLayoutProperty.INLINE_COMMENT.value: (
                    "Snowflake renders no inline table comment"
                ),
            },
        )
        return CreateTableLayoutSuggestion(
            status=SuggestionAnswerStatus.SATISFIED,
            state=SuggestionValueState.VALUED,
            strategy=(
                CreateTableLayoutStrategy.SINGLE
                if inline_index and inline_comment
                else CreateTableLayoutStrategy.SPLIT
            ),
            inline_index=inline_index,
            inline_comment=inline_comment,
            property_reports=reports,
        )


__all__ = ["SnowflakeCreateTableLayoutSuggestionMixin"]
