# tests/rhosocial/activerecord_snowflake_test/feature/backend/snowflake/test_partition_suggestion_contract.py
"""Snowflake's partition suggestions answer explicit, structured refusals.

Snowflake has no declarative (RANGE/LIST/HASH) table partitioning: standard
tables are micro-partitioned automatically, and data layout is controlled by
``CLUSTER BY`` clustering keys, which is not partitioning. Every partition
lifecycle suggestion therefore refuses with ``refused`` + ``absent`` and a
non-empty tuple of ``PartitionOperation`` alternatives rather than falling
silent, so a caller can distinguish "this backend has no mechanism" from "no
action needed". The one operation with an ordinary DDL mechanism is the
whole-table drop, which adapts the backend's DROP TABLE answer.

Each refusal reports exactly the plan properties it was asked about, with the
reason on the property report -- never on the value.
"""

import pytest
from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.suggestion import (
    CreateTableRequest,
    DropTableRequest,
    PartitionOperation,
    PartitionProperty,
    PartitionRequest,
    PartitionStrategy,
    SuggestionAnswerStatus,
    SuggestionValueState,
)
from rhosocial.activerecord.migration.manager import TableMigrationManager
from rhosocial.activerecord.backend.suggestion.protocols import (
    CreateTableSuggestionSupport,
    DropTableSuggestionSupport,
    PartitionAddSuggestionSupport,
    PartitionBuildSuggestionSupport,
    PartitionDropSuggestionSupport,
    PartitionMergeSuggestionSupport,
    PartitionRemovePartitioningSuggestionSupport,
    PartitionRetentionSuggestionSupport,
    PartitionSplitSuggestionSupport,
    PartitionTableDropSuggestionSupport,
)

from rhosocial.activerecord.backend.impl.snowflake.dialect import SnowflakeDialect


#: Every lifecycle intent Snowflake answers, with its method and protocol.
INTENTS = [
    ("build", "suggest_partition_build", PartitionBuildSuggestionSupport),
    ("add", "suggest_partition_add", PartitionAddSuggestionSupport),
    ("drop", "suggest_partition_drop", PartitionDropSuggestionSupport),
    ("retention", "suggest_partition_retention", PartitionRetentionSuggestionSupport),
    ("table_drop", "suggest_partition_table_drop", PartitionTableDropSuggestionSupport),
    (
        "remove_partitioning",
        "suggest_partition_remove_partitioning",
        PartitionRemovePartitioningSuggestionSupport,
    ),
    ("split", "suggest_partition_split", PartitionSplitSuggestionSupport),
    ("merge", "suggest_partition_merge", PartitionMergeSuggestionSupport),
]

#: The plan properties each intent asks about; a refusal reports all of them
#: (and nothing it was not asked about).
REQUESTED = {
    "build": (
        PartitionProperty.STRATEGY,
        PartitionProperty.KEYS,
        PartitionProperty.DEFINITIONS,
    ),
    "add": (
        PartitionProperty.TABLE,
        PartitionProperty.DEFINITIONS,
        PartitionProperty.SOURCE,
        PartitionProperty.SUBPARTITION,
    ),
    "drop": (PartitionProperty.TABLE, PartitionProperty.NAMES),
    "retention": (
        PartitionProperty.STRATEGY,
        PartitionProperty.CUTOFF,
        PartitionProperty.TABLE,
        PartitionProperty.DEFINITIONS,
    ),
    "table_drop": (PartitionProperty.TABLE,),
    "remove_partitioning": (PartitionProperty.TABLE,),
    "split": (
        PartitionProperty.TABLE,
        PartitionProperty.SOURCE,
        PartitionProperty.TARGET,
    ),
    "merge": (
        PartitionProperty.STRATEGY,
        PartitionProperty.TABLE,
        PartitionProperty.SOURCE,
        PartitionProperty.TARGET,
    ),
}


@pytest.fixture
def dialect():
    return SnowflakeDialect(version=(8, 0, 0))


def _request(intent, dialect):
    """Build one explicit request, with a real Table where the field is one."""
    requested = REQUESTED[intent]
    if intent == "build":
        return PartitionRequest.for_build(
            PartitionStrategy.HASH, requested=requested
        )
    if intent == "add":
        return PartitionRequest.for_add(PartitionStrategy.RANGE, requested=requested)
    if intent == "drop":
        return PartitionRequest.for_drop(PartitionStrategy.LIST, requested=requested)
    if intent == "retention":
        return PartitionRequest.for_retention(
            PartitionStrategy.RANGE, requested=requested
        )
    if intent == "table_drop":
        return PartitionRequest.for_table_drop(
            PartitionStrategy.HASH,
            table=Table(dialect, "events"),
            requested=requested,
        )
    if intent == "remove_partitioning":
        return PartitionRequest.for_remove_partitioning(
            PartitionStrategy.RANGE, requested=requested
        )
    if intent == "split":
        return PartitionRequest.for_split(PartitionStrategy.LIST, requested=requested)
    return PartitionRequest.for_merge(PartitionStrategy.RANGE, requested=requested)


@pytest.mark.parametrize("intent,method,protocol", INTENTS, ids=[i[0] for i in INTENTS])
def test_every_protocol_is_satisfied(dialect, intent, method, protocol):
    assert isinstance(dialect, protocol)


def test_table_lifecycle_is_a_pair(dialect):
    assert isinstance(dialect, CreateTableSuggestionSupport)
    assert isinstance(dialect, DropTableSuggestionSupport)
    created = dialect.suggest_create_table(
        CreateTableRequest(table=Table(dialect, "events"), requested=(PartitionProperty.TABLE,))
    )
    assert created.status is SuggestionAnswerStatus.SATISFIED
    assert created.state is SuggestionValueState.ABSORBED
    dropped = dialect.suggest_drop_table(
        DropTableRequest(table=Table(dialect, "events"), requested=(PartitionProperty.TABLE,))
    )
    assert dropped.state is SuggestionValueState.VALUED


@pytest.mark.parametrize(
    "intent,method,protocol",
    [case for case in INTENTS if case[0] != "table_drop"],
    ids=[case[0] for case in INTENTS if case[0] != "table_drop"],
)
def test_every_partition_only_intent_refuses_structurally(
    dialect, intent, method, protocol
):
    suggestion = getattr(dialect, method)(_request(intent, dialect))
    assert suggestion.status is SuggestionAnswerStatus.REFUSED
    assert suggestion.state is SuggestionValueState.ABSENT
    assert suggestion.operations == ()
    assert suggestion.alternatives
    assert all(isinstance(item, PartitionOperation) for item in suggestion.alternatives)
    # The reason is not a field of the value any more.
    assert not hasattr(suggestion, "reason")


def test_table_drop_uses_the_ordinary_drop_table_answer(dialect):
    suggestion = dialect.suggest_partition_table_drop(_request("table_drop", dialect))
    assert suggestion.state is SuggestionValueState.VALUED
    assert len(suggestion.operations) == 1
    assert suggestion.operations[0].to_sql()[0] == 'DROP TABLE "events"'


def test_automatic_partitioning_does_not_turn_a_suggestion_into_an_action(dialect):
    """The capability is automatic, yet there is no partition DDL to suggest."""
    assert dialect.supports_automatic_partitioning() is True
    assert dialect.supports_table_partitioning() is False
    for intent, method, _protocol in INTENTS:
        if intent == "table_drop":
            continue
        assert (
            getattr(dialect, method)(_request(intent, dialect)).state
            is SuggestionValueState.ABSENT
        )


@pytest.mark.parametrize("intent,method,protocol", INTENTS, ids=[i[0] for i in INTENTS])
def test_property_reports_cover_the_request_only(dialect, intent, method, protocol):
    requested = REQUESTED[intent]
    reports = getattr(dialect, method)(_request(intent, dialect)).property_reports
    assert [report.name for report in reports] == list(requested)
    assert len(reports) == len(requested)
    assert all(report.reason for report in reports if not report.honoured)


@pytest.mark.parametrize("intent,method,protocol", INTENTS, ids=[i[0] for i in INTENTS])
def test_resolution_carries_the_backend_answer(dialect, intent, method, protocol):
    request = _request(intent, dialect)
    resolution = TableMigrationManager.partition_suggestion_outcome(dialect, request)
    expected = getattr(dialect, method)(request)
    assert resolution.implemented is True
    if intent == "table_drop":
        # The drop statement is an expression without value equality.
        assert resolution.answer.status is expected.status
        assert resolution.answer.state is expected.state
        assert [operation.to_sql() for operation in resolution.answer.operations] == [
            operation.to_sql() for operation in expected.operations
        ]
    else:
        assert resolution.answer == expected


def test_an_unimplemented_operation_is_structurally_absent(dialect):
    request = PartitionRequest.for_truncate(PartitionStrategy.RANGE)
    resolution = TableMigrationManager.partition_suggestion_outcome(dialect, request)
    assert resolution.implemented is False
    assert resolution.answer is None
