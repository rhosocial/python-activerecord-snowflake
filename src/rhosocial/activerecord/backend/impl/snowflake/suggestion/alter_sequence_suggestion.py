# src/rhosocial/activerecord/backend/impl/snowflake/suggestion/alter_sequence_suggestion.py
"""Snowflake's per-operation ALTER SEQUENCE suggestions.

Creating and dropping a sequence are native statement objects.  Changing one in
place is not: the request this contract carries is a rename (or an option
change), and the expression layer has no rename node for ``ALTER SEQUENCE ...
RENAME TO``, so the operation is refused with the separate-statement route.
"""

from __future__ import annotations

from ....expression.objects import Sequence, Table
from ....expression.statements import CreateSequenceStatement, DropSequenceStatement
from ....suggestion import (
    AlterAlterSequenceRequest,
    AlterAlterSequenceSuggestion,
    AlterCreateSequenceRequest,
    AlterCreateSequenceSuggestion,
    AlterDropSequenceRequest,
    AlterDropSequenceSuggestion,
    AlterStep,
    AlterStepRole,
    ChangePointFallback,
)
from ._alter_common import _refused, _valued

__all__ = ["SnowflakeAlterSequenceSuggestionMixin"]


class SnowflakeAlterSequenceSuggestionMixin:
    """Answer sequence create, drop and alter separately."""

    def suggest_alter_create_sequence(
        self, request: AlterCreateSequenceRequest
    ) -> AlterCreateSequenceSuggestion:
        table = request.table
        if not isinstance(table, Table):
            return _refused(
                request,
                AlterCreateSequenceSuggestion,
                reason="ALTER TABLE needs an expression Table reference",
                fallbacks=(ChangePointFallback.SUPPLY_DECLARATION,),
            )
        if not self.supports_create_sequence():
            return _refused(
                request,
                AlterCreateSequenceSuggestion,
                reason="Snowflake cannot create a sequence",
                fallbacks=(ChangePointFallback.MIGRATION,),
            )
        if not request.name:
            return _refused(
                request,
                AlterCreateSequenceSuggestion,
                reason="a CREATE sequence needs a sequence name",
                fallbacks=(ChangePointFallback.SUPPLY_FIELD,),
            )
        step = AlterStep(
            AlterStepRole.SEQUENCE_CREATE,
            CreateSequenceStatement(self, Sequence(self, request.name), owned_by=request.owned_by),
            target=request.name,
        )
        return _valued(self, request, AlterCreateSequenceSuggestion, (step,))

    def suggest_alter_drop_sequence(
        self, request: AlterDropSequenceRequest
    ) -> AlterDropSequenceSuggestion:
        table = request.table
        if not isinstance(table, Table):
            return _refused(
                request,
                AlterDropSequenceSuggestion,
                reason="ALTER TABLE needs an expression Table reference",
                fallbacks=(ChangePointFallback.SUPPLY_DECLARATION,),
            )
        if not self.supports_drop_sequence():
            return _refused(
                request,
                AlterDropSequenceSuggestion,
                reason="Snowflake cannot drop a sequence",
                fallbacks=(ChangePointFallback.MIGRATION,),
            )
        if request.if_exists and not self.supports_sequence_if_exists():
            return _refused(
                request,
                AlterDropSequenceSuggestion,
                reason="Snowflake does not support DROP SEQUENCE IF EXISTS",
                fallbacks=(ChangePointFallback.OTHER_CLAUSE,),
            )
        step = AlterStep(
            AlterStepRole.SEQUENCE_DROP,
            DropSequenceStatement(self, Sequence(self, request.name), if_exists=request.if_exists),
            target=request.name,
        )
        return _valued(self, request, AlterDropSequenceSuggestion, (step,))

    def suggest_alter_alter_sequence(
        self, request: AlterAlterSequenceRequest
    ) -> AlterAlterSequenceSuggestion:
        table = request.table
        if not isinstance(table, Table):
            return _refused(
                request,
                AlterAlterSequenceSuggestion,
                reason="ALTER TABLE needs an expression Table reference",
                fallbacks=(ChangePointFallback.SUPPLY_DECLARATION,),
            )
        return _refused(
            request,
            AlterAlterSequenceSuggestion,
            reason=(
                "Snowflake renames a sequence only with ALTER SEQUENCE ... RENAME TO, "
                "which has no expression node here; issue it as a separate statement"
            ),
            fallbacks=(ChangePointFallback.OTHER_CLAUSE,),
        )
