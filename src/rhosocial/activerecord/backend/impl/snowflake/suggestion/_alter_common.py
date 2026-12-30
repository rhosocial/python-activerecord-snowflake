# src/rhosocial/activerecord/backend/impl/snowflake/suggestion/_alter_common.py
"""Shared value creators for Snowflake's per-operation ALTER suggestion mixins.

Each ALTER operation has its own request class, protocol, method and frozen
value class. These helpers assemble a decision a mixin already made into that
value: the property reports always cover the request, a refusal always names a
typed alternative or fallback and a reason, and a valued answer always carries
one statement per step.

Nothing here decides *what* Snowflake can do; a mixin passes its own reason and
route so the answer says why, not only that.
"""

from __future__ import annotations

from typing import Any, Mapping, Optional, Sequence

from ....suggestion import (
    SuggestionAnswerStatus,
    SuggestionValueState,
    chain_advisories,
    dialect_transactional_ddl,
    failure_policy,
    suggestion_property_reports,
)

__all__ = ["_reports", "_refused", "_valued"]


def _reports(
    request: Any,
    honoured: Sequence[str] = (),
    reasons: Optional[Mapping[str, str]] = None,
):
    """One report per requested property, in request order."""
    return suggestion_property_reports(
        tuple(item.value for item in request.requested), honoured, reasons
    )


def _all_unhonoured(request: Any, reason: str) -> dict:
    """A reason for every requested property of a refused request."""
    return {item.value: reason for item in request.requested}


def _refused(
    request: Any,
    value_class: Any,
    *,
    reason: str,
    alternatives: Sequence[Any] = (),
    fallbacks: Sequence[Any] = (),
    honoured: Sequence[str] = (),
    reasons: Optional[Mapping[str, str]] = None,
) -> Any:
    """Create one operation's explicit refusal.

    At least one typed route must be named: another ALTER operation that can
    answer the same intent, or a route outside ALTER. The reason is repeated on
    every requested property that was not honoured, so a report is never a bare
    ``False``.
    """
    if not alternatives and not fallbacks:
        raise ValueError("a refusal must name an alternative or a fallback")
    report_reasons = _all_unhonoured(request, reason)
    report_reasons.update(reasons or {})
    return value_class(
        status=SuggestionAnswerStatus.REFUSED,
        state=SuggestionValueState.ABSENT,
        alternatives=tuple(alternatives),
        fallbacks=tuple(fallbacks),
        reason=reason,
        property_reports=_reports(request, honoured, report_reasons),
    )


def _valued(
    dialect: Any,
    request: Any,
    value_class: Any,
    steps: Sequence[Any],
    *,
    honoured: Sequence[str] = (),
    reasons: Optional[Mapping[str, str]] = None,
    requires_data: bool = False,
    rebuild: Any = None,
) -> Any:
    """Create one operation's satisfied, valued answer.

    ``honoured`` defaults to every requested property; a mixin narrows it with
    ``reasons`` when the plan cannot honour one of them.  ``requires_data``
    marks a chain that needs a data route before it is safe to run, and
    ``rebuild`` carries that route's plan when the backend has one.
    """
    steps = tuple(steps)
    transactional = dialect_transactional_ddl(dialect)
    count = len(steps)
    if not honoured:
        honoured = tuple(item.value for item in request.requested)
    return value_class(
        status=SuggestionAnswerStatus.SATISFIED,
        state=SuggestionValueState.VALUED,
        steps=steps,
        property_reports=_reports(request, honoured, reasons),
        failure_policy=failure_policy(transactional, count),
        advisories=chain_advisories(transactional, count),
        requires_data=requires_data,
        rebuild=rebuild,
    )
