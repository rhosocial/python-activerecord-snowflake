# src/rhosocial/activerecord/backend/impl/snowflake/suggestion/_common.py
"""Shared value creators for Snowflake's partition suggestion mixins.

Snowflake's standard tables are micro-partitioned by the engine, so every
partition-maintenance operation is either refused or -- for the whole-table
drop -- served by ordinary table DDL. These helpers assemble a choice the mixin
already made into the one frozen value class of the operation; a reason for an
unhonoured property belongs on that property's report.
"""

from __future__ import annotations

from typing import Any

from ....suggestion import (
    PartitionOperation,
    SuggestionAnswerStatus,
    SuggestionValueState,
    partition_property_reports,
)

__all__ = ["_no_action", "_refused", "_valued"]


def _valued(
    request: Any,
    suggestion_class: Any,
    operations: Any,
    honoured: Any = (),
    reasons: Any = None,
) -> Any:
    """Create one operation's satisfied, valued answer."""
    return suggestion_class(
        status=SuggestionAnswerStatus.SATISFIED,
        state=SuggestionValueState.VALUED,
        operations=tuple(operations),
        property_reports=partition_property_reports(request.requested, honoured, reasons),
    )


def _no_action(
    request: Any,
    suggestion_class: Any,
    honoured: Any = (),
    reasons: Any = None,
) -> Any:
    """Create a satisfied answer for which no statement is necessary."""
    return suggestion_class(
        status=SuggestionAnswerStatus.SATISFIED,
        state=SuggestionValueState.ABSENT,
        property_reports=partition_property_reports(request.requested, honoured, reasons),
    )


def _refused(
    request: Any,
    suggestion_class: Any,
    alternatives: Any = None,
    honoured: Any = (),
    reasons: Any = None,
) -> Any:
    """Create an absent refusal whose alternatives are partition operations.

    Omitting ``alternatives`` means "ask for this operation again with the
    missing or corrected input". A mixin passes an explicit tuple when
    Snowflake has a different operation to offer for the same intent.
    """
    if alternatives is None:
        alternatives = (request.operation,)
    report_reasons = {
        name: "Snowflake cannot honour this property for the requested operation"
        for name in request.requested
    }
    report_reasons.update(reasons or {})
    return suggestion_class(
        status=SuggestionAnswerStatus.REFUSED,
        state=SuggestionValueState.ABSENT,
        alternatives=tuple(PartitionOperation(item) for item in alternatives),
        property_reports=partition_property_reports(request.requested, honoured, report_reasons),
    )
