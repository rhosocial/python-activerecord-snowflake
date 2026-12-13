# tests/rhosocial/activerecord_snowflake_test/feature/backend/snowflake/test_partition_suggestion_contract.py
"""Snowflake's partition suggestions answer explicit, structured refusals.

Snowflake has no declarative (RANGE/LIST/HASH) table partitioning: standard
tables are micro-partitioned automatically, and data layout is controlled by
``CLUSTER BY`` clustering keys, which is not partitioning. The partition
lifecycle intents that have a protocol therefore refuse with ``refused`` +
``absent`` and a non-empty tuple of ``PartitionOperation`` alternatives rather
than falling silent, so a caller can distinguish "this backend has no
mechanism" from "no action needed". The one operation with an ordinary DDL
mechanism is the whole-table drop, which adapts the backend's DROP TABLE
answer. Every other operation has no protocol at all: that is a structural
skip (``implemented=False``), not an ``absent`` value.

Each refusal reports exactly the plan properties it was asked about, with the
reason on the property report -- never on the value.
"""

import pytest
from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.suggestion import (
    CreateTableRequest,
    DropTableRequest,
    PartitionAddRequest,
    PartitionAnalyzeRequest,
    PartitionAttachRequest,
    PartitionBuildRequest,
    PartitionCheckRequest,
    PartitionCoalesceRequest,
    PartitionDetachRequest,
    PartitionDropRequest,
    PartitionExchangeRequest,
    PartitionMergeRequest,
    PartitionMoveRequest,
    PartitionOperation,
    PartitionOptimizeRequest,
    PartitionProperty,
    PartitionRebuildRequest,
    PartitionRemovePartitioningRequest,
    PartitionRepairRequest,
    PartitionRetentionRequest,
    PartitionSplitRequest,
    PartitionStrategy,
    PartitionSubAddRequest,
    PartitionSubCoalesceRequest,
    PartitionSubDropRequest,
    PartitionSubExchangeRequest,
    PartitionSubMergeRequest,
    PartitionSubMoveRequest,
    PartitionSubSplitRequest,
    PartitionTableDropRequest,
    PartitionTruncateRequest,
    SuggestionAnswerStatus,
    SuggestionValueState,
    resolve_partition_suggestion,
)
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

#: The operations Snowflake answers; every other operation has no protocol.
IMPLEMENTED = {PartitionOperation(intent) for intent, _method, _protocol in INTENTS}

#: One request class per operation: one operation, one request, one protocol.
REQUEST_CLASSES = {
    PartitionOperation.BUILD: PartitionBuildRequest,
    PartitionOperation.ADD: PartitionAddRequest,
    PartitionOperation.DROP: PartitionDropRequest,
    PartitionOperation.TRUNCATE: PartitionTruncateRequest,
    PartitionOperation.DETACH: PartitionDetachRequest,
    PartitionOperation.ATTACH: PartitionAttachRequest,
    PartitionOperation.EXCHANGE: PartitionExchangeRequest,
    PartitionOperation.SPLIT: PartitionSplitRequest,
    PartitionOperation.MERGE: PartitionMergeRequest,
    PartitionOperation.COALESCE: PartitionCoalesceRequest,
    PartitionOperation.REMOVE_PARTITIONING: PartitionRemovePartitioningRequest,
    PartitionOperation.MOVE: PartitionMoveRequest,
    PartitionOperation.ANALYZE: PartitionAnalyzeRequest,
    PartitionOperation.CHECK: PartitionCheckRequest,
    PartitionOperation.OPTIMIZE: PartitionOptimizeRequest,
    PartitionOperation.REBUILD: PartitionRebuildRequest,
    PartitionOperation.REPAIR: PartitionRepairRequest,
    PartitionOperation.RETENTION: PartitionRetentionRequest,
    PartitionOperation.TABLE_DROP: PartitionTableDropRequest,
    PartitionOperation.SUB_ADD: PartitionSubAddRequest,
    PartitionOperation.SUB_DROP: PartitionSubDropRequest,
    PartitionOperation.SUB_SPLIT: PartitionSubSplitRequest,
    PartitionOperation.SUB_MERGE: PartitionSubMergeRequest,
    PartitionOperation.SUB_MOVE: PartitionSubMoveRequest,
    PartitionOperation.SUB_EXCHANGE: PartitionSubExchangeRequest,
    PartitionOperation.SUB_COALESCE: PartitionSubCoalesceRequest,
}

#: The plan properties each answered intent asks about; a refusal reports all
#: of them (and nothing it was not asked about).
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
    """Build the one request class of ``intent``, with a real Table where read."""
    operation = PartitionOperation(intent)
    fields = {}
    if intent in REQUESTED:
        fields["requested"] = REQUESTED[intent]
    if operation is PartitionOperation.TABLE_DROP:
        fields["table"] = Table(dialect, "events")
    return REQUEST_CLASSES[operation](PartitionStrategy.RANGE, **fields)


@pytest.mark.parametrize("intent,method,protocol", INTENTS, ids=[i[0] for i in INTENTS])
def test_every_protocol_is_satisfied(dialect, intent, method, protocol):
    assert isinstance(dialect, protocol)


@pytest.mark.parametrize(
    "operation",
    [operation for operation in PartitionOperation if operation not in IMPLEMENTED],
    ids=[operation.value for operation in PartitionOperation if operation not in IMPLEMENTED],
)
def test_every_other_operation_is_a_structural_skip(dialect, operation):
    resolution = resolve_partition_suggestion(dialect, _request(operation.value, dialect))
    assert resolution.implemented is False
    assert resolution.answer is None


@pytest.mark.parametrize("intent,method,protocol", INTENTS, ids=[i[0] for i in INTENTS])
def test_every_answered_operation_resolves_to_a_typed_answer(dialect, intent, method, protocol):
    resolution = resolve_partition_suggestion(dialect, _request(intent, dialect))
    assert resolution.implemented is True
    assert resolution.answer is not None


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
def test_every_partition_only_intent_refuses_structurally(dialect, intent, method, protocol):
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
            getattr(dialect, method)(_request(intent, dialect)).state is SuggestionValueState.ABSENT
        )


@pytest.mark.parametrize("intent,method,protocol", INTENTS, ids=[i[0] for i in INTENTS])
def test_property_reports_cover_the_request_only(dialect, intent, method, protocol):
    requested = REQUESTED[intent]
    reports = getattr(dialect, method)(_request(intent, dialect)).property_reports
    assert [report.name for report in reports] == list(requested)
    assert len(reports) == len(requested)
    assert all(report.reason for report in reports if not report.honoured)
