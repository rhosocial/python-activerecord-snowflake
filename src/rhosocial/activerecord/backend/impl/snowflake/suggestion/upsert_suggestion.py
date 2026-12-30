# src/rhosocial/activerecord/backend/impl/snowflake/suggestion/upsert_suggestion.py
"""Snowflake's upsert answer.

Snowflake hands the "insert this row, or update the one that is already there"
intent to ``MERGE INTO`` -- a statement of its own, not a clause that hangs off
``INSERT``. There is therefore no INSERT conflict clause to point a caller at,
and every table request is refused with the statement form named as the route.
A view is not assumed writable at all, which is a different refusal and a
different alternative.

A refusal is a value here, never an exception: this module answers what the
dialect can do (nothing, on the INSERT side), and the model layer decides what
to raise from that answer. Neither reason mentions a mechanism, because the
``MERGE`` spelling is the formatter's business, not this value's.
"""

from __future__ import annotations

from ....suggestion import (
    ObjectKind,
    SuggestionAnswerStatus,
    UpsertFallback,
    UpsertRequest,
    UpsertSuggestion,
)

__all__ = ["SnowflakeUpsertSuggestionMixin"]

#: One frozen refusal: Snowflake expresses the intent with a separate statement.
_MERGE_IS_A_SEPARATE_STATEMENT = UpsertSuggestion(
    status=SuggestionAnswerStatus.REFUSED,
    alternatives=(UpsertFallback.OTHER_STATEMENT,),
    reason="upsert here is MERGE, a separate statement, not an INSERT conflict clause",
)

#: A view is not assumed writable, so the conflict question does not arise.
_NOT_WRITABLE = UpsertSuggestion(
    status=SuggestionAnswerStatus.REFUSED,
    alternatives=(UpsertFallback.WRITABLE_OBJECT,),
    reason="a view is not assumed writable",
)


class SnowflakeUpsertSuggestionMixin:
    """Refuse the INSERT conflict clause question; Snowflake answers it with MERGE."""

    def suggest_upsert(self, request: UpsertRequest) -> UpsertSuggestion:
        """Answer the upsert question with the refusal this dialect has.

        Every table request is refused alike: ``DO_NOTHING``, ``DO_UPDATE``, a
        named target, a guarded update and a batch only differ in what a clause
        would have to express, and no clause exists to express any of it. The
        request is read for its object kind alone.
        """
        if request.object_kind is ObjectKind.VIEW:
            return _NOT_WRITABLE
        return _MERGE_IS_A_SEPARATE_STATEMENT
