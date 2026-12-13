# src/rhosocial/activerecord/backend/impl/snowflake/suggestion/alter_comment_suggestion.py
"""Snowflake's ALTER COMMENT suggestion.

Snowflake spells a table or column comment as a standalone ``COMMENT ON``
statement, so the operation is native for both targets.  A column comment needs
the column name, and a change that carries neither new text nor a clear marker
cannot be turned into a statement.
"""

from __future__ import annotations

from ....expression.objects import Table
from ....expression.statements import CommentObjectType, CommentOnStatement
from ....suggestion import (
    AlterCommentRequest,
    AlterCommentSuggestion,
    AlterStep,
    AlterStepRole,
    ChangePointFallback,
    CommentTarget,
    TableObjectOperation,
)
from ._alter_common import _refused, _valued

__all__ = ["SnowflakeAlterCommentSuggestionMixin"]


class SnowflakeAlterCommentSuggestionMixin:
    """Answer a table or column comment change with ``COMMENT ON``."""

    def suggest_alter_comment(self, request: AlterCommentRequest) -> AlterCommentSuggestion:
        table = request.table
        if not isinstance(table, Table):
            return _refused(
                request,
                AlterCommentSuggestion,
                reason="ALTER TABLE needs an expression Table reference",
                fallbacks=(ChangePointFallback.SUPPLY_DECLARATION,),
            )
        if request.target is CommentTarget.COLUMN:
            if not request.column:
                return _refused(
                    request,
                    AlterCommentSuggestion,
                    reason="a column comment change needs a column name",
                    fallbacks=(ChangePointFallback.SUPPLY_FIELD,),
                )
            object_type = CommentObjectType.COLUMN
            column = request.column
            target = column
        else:
            object_type = CommentObjectType.TABLE
            column = None
            target = "table"
        if request.change is TableObjectOperation.DROP or request.clear:
            text = None
        elif request.new_text is not None:
            text = request.new_text
        elif request.old_text is not None:
            # The full old -> new declaration lost its comment but did not
            # mark ``clear``; the difference is the clear.
            text = None
        else:
            return _refused(
                request,
                AlterCommentSuggestion,
                reason="the comment change carries no text and is not marked clear",
                fallbacks=(ChangePointFallback.SUPPLY_FIELD,),
            )
        step = AlterStep(
            AlterStepRole.COMMENT,
            CommentOnStatement(self, object_type, table, text, column=column),
            target=target,
        )
        return _valued(self, request, AlterCommentSuggestion, (step,))
