# src/rhosocial/activerecord/backend/impl/snowflake/suggestion/string_concatenation_suggestion.py
"""Snowflake's string-concatenation spelling suggestion.

Core's ``format_concatenation_operation`` asks the dialect how it joins text
through ``suggest_string_concatenation()``. Snowflake uses the standard ``||``
operator, so the answer names that mechanism and carries no function name; a
request for the function mechanism is refused (strict) or downgraded with an
``honoured=False`` report, never silently substituted.
"""

from rhosocial.activerecord.backend.suggestion.definitions import (
    StringConcatenationRequest,
    StringConcatenationSuggestion,
)
from rhosocial.activerecord.backend.suggestion.definitions.string_concatenation import (
    concatenation_answer,
)

#: One immutable default: the request is frozen, so sharing it is safe.
_DEFAULT_STRING_CONCATENATION_REQUEST = StringConcatenationRequest()


class SnowflakeStringConcatenationSuggestionMixin:
    """Snowflake concatenates strings with ``||`` (no function form).

    Deliberately a plain class rather than a subclass of the runtime-checkable
    protocol: a protocol subclass placed ahead of ``SQLDialectBase`` can
    intercept ``super().__init__()`` and lose the dialect's version and
    validation state. The dialect still satisfies the protocol structurally.
    """

    def suggest_string_concatenation(
        self,
        request: StringConcatenationRequest = _DEFAULT_STRING_CONCATENATION_REQUEST,
    ) -> StringConcatenationSuggestion:
        """Answer the operator mechanism, or refuse a function request."""
        return concatenation_answer(None, request, type(self).__name__)


__all__ = ["SnowflakeStringConcatenationSuggestionMixin"]
