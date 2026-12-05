# tests/rhosocial/activerecord_snowflake_test/feature/backend/snowflake/test_partition_suggestion_contract.py
"""Snowflake's eight partition suggestions answer an explicit "unsupported".

Snowflake has no declarative (RANGE/LIST/HASH) table partitioning: standard
tables are micro-partitioned automatically, and data layout is controlled by
``CLUSTER BY`` clustering keys, which is not partitioning. Every partition
lifecycle suggestion therefore reports the explicit ``False`` state rather than
silence, so a caller can distinguish "this backend has no mechanism" from "no
action needed". Each refusal also names the engine-managed reason and reports
the plan properties it was asked to honour, so the gap is explainable. The
strategies, requested properties and reported property names all come from
core's closed ``PartitionStrategy`` / ``PartitionProperty`` enums; they remain
plain ``str`` for callers that still spell the historical words.
"""

import pytest
from rhosocial.activerecord.backend.dialect.partition_capability import (
    PartitionCapability,
)
from rhosocial.activerecord.backend.suggestion import (
    PartitionProperty,
    PartitionRequest,
    PartitionStrategy,
)
from rhosocial.activerecord.backend.suggestion.protocols import (
    PartitionAddSuggestionSupport,
    PartitionBuildSuggestionSupport,
    PartitionDropSuggestionSupport,
    PartitionMergeSuggestionSupport,
    PartitionRetentionSuggestionSupport,
    PartitionSplitSuggestionSupport,
    PartitionTableAlterSuggestionSupport,
    PartitionTableDropSuggestionSupport,
)
from rhosocial.activerecord.base.derivation import partition_suggestion_outcome

from rhosocial.activerecord.backend.impl.snowflake.dialect import SnowflakeDialect

INTENTS = [
    ("build", "suggest_partition_build", PartitionBuildSuggestionSupport),
    ("add", "suggest_partition_add", PartitionAddSuggestionSupport),
    ("drop", "suggest_partition_drop", PartitionDropSuggestionSupport),
    ("retention", "suggest_partition_retention", PartitionRetentionSuggestionSupport),
    ("table_drop", "suggest_partition_table_drop", PartitionTableDropSuggestionSupport),
    ("table_alter", "suggest_partition_table_alter", PartitionTableAlterSuggestionSupport),
    ("split", "suggest_partition_split", PartitionSplitSuggestionSupport),
    ("merge", "suggest_partition_merge", PartitionMergeSuggestionSupport),
]

#: The plan properties each intent asks about; a refusal must report all of
#: them (and nothing it was not asked about).
REQUESTED = {
    "build": (
        PartitionProperty.STRATEGY,
        PartitionProperty.TABLE,
        PartitionProperty.KEYS,
        PartitionProperty.DEFINITIONS,
    ),
    "add": (
        PartitionProperty.STRATEGY,
        PartitionProperty.TABLE,
        PartitionProperty.PARTITIONS,
        PartitionProperty.DEFINITIONS,
    ),
    "drop": (
        PartitionProperty.STRATEGY,
        PartitionProperty.TABLE,
        PartitionProperty.NAMES,
    ),
    "retention": (
        PartitionProperty.STRATEGY,
        PartitionProperty.TABLE,
        PartitionProperty.DEFINITIONS,
        PartitionProperty.CUTOFF,
    ),
    "table_drop": (PartitionProperty.STRATEGY, PartitionProperty.TABLE),
    "table_alter": (
        PartitionProperty.STRATEGY,
        PartitionProperty.TABLE,
        PartitionProperty.MODE,
    ),
    "split": (
        PartitionProperty.STRATEGY,
        PartitionProperty.TABLE,
        PartitionProperty.PARTITIONS,
        PartitionProperty.DEFINITIONS,
    ),
    "merge": (
        PartitionProperty.STRATEGY,
        PartitionProperty.TABLE,
        PartitionProperty.PARTITIONS,
    ),
}

#: One explicit request per intent, each narrowed to the properties pinned
#: above so the refusal's reports stay exactly the same.
REQUESTS = {
    "build": lambda: PartitionRequest.for_build(
        PartitionStrategy.HASH, requested=REQUESTED["build"]
    ),
    "add": lambda: PartitionRequest.for_add(PartitionStrategy.RANGE, requested=REQUESTED["add"]),
    "drop": lambda: PartitionRequest.for_drop(PartitionStrategy.LIST, requested=REQUESTED["drop"]),
    "retention": lambda: PartitionRequest.for_retention(
        PartitionStrategy.RANGE, requested=REQUESTED["retention"]
    ),
    "table_drop": lambda: PartitionRequest.for_table_drop(
        PartitionStrategy.HASH, requested=REQUESTED["table_drop"]
    ),
    "table_alter": lambda: PartitionRequest.for_table_alter(
        PartitionStrategy.RANGE, requested=REQUESTED["table_alter"]
    ),
    "split": lambda: PartitionRequest.for_split(
        PartitionStrategy.LIST, requested=REQUESTED["split"]
    ),
    "merge": lambda: PartitionRequest.for_merge(
        PartitionStrategy.RANGE, requested=REQUESTED["merge"]
    ),
}


@pytest.fixture
def dialect():
    return SnowflakeDialect(version=(8, 0, 0))


@pytest.mark.parametrize("intent,method,protocol", INTENTS, ids=[i[0] for i in INTENTS])
def test_every_protocol_is_satisfied(dialect, intent, method, protocol):
    assert isinstance(dialect, protocol)


@pytest.mark.parametrize("intent,method,protocol", INTENTS, ids=[i[0] for i in INTENTS])
def test_every_intent_reports_explicit_unsupported(dialect, intent, method, protocol):
    suggestion = getattr(dialect, method)(REQUESTS[intent]())
    assert suggestion.operations is False


def test_nothing_is_silently_no_action(dialect):
    """Silence (None) would hide the capability gap; False names it."""
    for intent, method, _protocol in INTENTS:
        assert getattr(dialect, method)(REQUESTS[intent]()).operations is not None


def test_automatic_partitioning_does_not_turn_a_suggestion_into_an_action(dialect):
    """The capability is AUTOMATIC, yet there is no partition DDL to suggest.

    Micro-partitions exist without user control, so no build/add/drop/... intent
    has an addressable object to operate on. The suggestions stay the explicit
    ``False`` state; a capability value never substitutes for a DDL spelling.
    """
    assert dialect.partition_capability() is PartitionCapability.AUTOMATIC
    assert dialect.supports_table_partitioning() is False
    for intent, method, _protocol in INTENTS:
        assert getattr(dialect, method)(REQUESTS[intent]()).operations is False


@pytest.mark.parametrize("intent,method,protocol", INTENTS, ids=[i[0] for i in INTENTS])
def test_refusal_names_the_engine_managed_reason(dialect, intent, method, protocol):
    """A refusal explains itself; it does not lean on the caller to guess."""
    suggestion = getattr(dialect, method)(REQUESTS[intent]())
    assert suggestion.reason
    assert "micro-partition" in suggestion.reason.lower()


@pytest.mark.parametrize("intent,method,protocol", INTENTS, ids=[i[0] for i in INTENTS])
def test_property_reports_cover_the_request_only(dialect, intent, method, protocol):
    """Every requested property is reported, none is invented, all refused."""
    requested = REQUESTED[intent]
    reports = getattr(dialect, method)(REQUESTS[intent]()).property_reports
    assert [report.name for report in reports] == list(requested)
    assert len(reports) == len(requested)
    assert all(report.honoured is False for report in reports)
    assert all(report.reason for report in reports)


@pytest.mark.parametrize("intent,method,protocol", INTENTS, ids=[i[0] for i in INTENTS])
def test_outcome_keeps_the_refusal_explanation(dialect, intent, method, protocol):
    """The consumed outcome carries reason and reports, not just ``False``."""
    suggestion = getattr(dialect, method)(REQUESTS[intent]())
    outcome = partition_suggestion_outcome(dialect, intent, REQUESTS[intent]())
    assert outcome.state == "unsupported"
    assert outcome.reason == suggestion.reason
    assert outcome.property_reports == suggestion.property_reports
    assert outcome.reports_cover(REQUESTED[intent])
