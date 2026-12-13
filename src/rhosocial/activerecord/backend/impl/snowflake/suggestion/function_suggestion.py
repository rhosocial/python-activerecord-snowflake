# src/rhosocial/activerecord/backend/impl/snowflake/suggestion/function_suggestion.py
"""Snowflake's answer to ``suggest_functions``.

Routine DDL (procedure/function) lives in :mod:`.mixins.routine`; its answer to
"which functions does this dialect render" is a catalogue question and belongs
here with the other suggestion values, so the routine mixin composes it as a
base rather than carrying the method itself.
"""

from __future__ import annotations

from rhosocial.activerecord.backend.suggestion.definitions import FunctionSuggestion


class SnowflakeFunctionSuggestionMixin:
    """Answer the SQL function catalogue for this dialect."""

    def suggest_functions(self) -> FunctionSuggestion:
        """Return the SQL function catalogue this dialect renders.

        Snowflake ships a large built-in function library, but this backend
        does not publish a catalogue. The suggestion says so with
        ``state="no-protocol"`` rather than an empty ``"actions"`` catalogue,
        which would read as "renders no functions" and make a function-gated
        test assert against a vocabulary that does not exist.
        """
        return FunctionSuggestion(frozenset(), state="no-protocol")


__all__ = ["SnowflakeFunctionSuggestionMixin"]
