# tests/rhosocial/activerecord_snowflake_test/feature/backend/snowflake/test_dml_returning_suggestion.py
"""Snowflake's DML-return suggestion.

Snowflake has no DML ``RETURNING``.  INSERT and UPDATE can only offer a
follow-up read after the write; DELETE gets none, because the only possible
read is before the write and Snowflake cannot make that pre-read stable (SELECT
takes no row lock and the engine is READ COMMITTED).  Every INSERT/UPDATE
follow-up joins the same explicit transaction: Snowflake is READ COMMITTED, and
a transaction sees its own writes while a different session does not.
"""

import pytest
from rhosocial.activerecord.backend.suggestion.definitions import (
    DMLOperation,
    DMLReturningFallback,
    DMLReturningRequest,
    DMLReturningSuggestion,
    FollowUpKeySource,
    FollowUpLock,
    FollowUpTiming,
    ObjectKind,
    PrimaryKeyShape,
    ReturningColumns,
    ReturningMechanism,
    ReturningResult,
    ReturningScope,
)
from rhosocial.activerecord.backend.suggestion.protocols import (
    DMLReturningSuggestionSupport,
)

from rhosocial.activerecord.backend.impl.snowflake.dialect import SnowflakeDialect


@pytest.fixture
def dialect():
    return SnowflakeDialect(version=(8, 0, 0))


IDENTITY_KEY = PrimaryKeyShape(columns=("id",), integer=True, database_generated=True)
STRING_KEY = PrimaryKeyShape(columns=("code",), integer=False, database_generated=False)
COMPOSITE_KEY = PrimaryKeyShape(
    columns=("tenant_id", "code"), integer=False, database_generated=False
)


def make_request(
    object_kind=ObjectKind.TABLE,
    primary_key=None,
    natural_key=False,
    caller_key=False,
    bulk=False,
    operation=DMLOperation.INSERT,
):
    return DMLReturningRequest(
        object_kind=object_kind,
        primary_key=primary_key,
        natural_key=natural_key,
        caller_key=caller_key,
        bulk=bulk,
        operation=operation,
    )


REQUESTED_FIELDS = (
    "object_kind",
    "primary_key",
    "natural_key",
    "caller_key",
    "bulk",
    "operation",
)


def assert_property_reports(answer, *, bulk):
    """Every answer reports all six request facts, not just the ones it likes."""
    names = [report.name for report in answer.property_reports]
    assert names == list(REQUESTED_FIELDS)
    unhonoured = [report for report in answer.property_reports if not report.honoured]
    if bulk:
        assert [report.name for report in unhonoured] == ["bulk"]
        assert unhonoured[0].reason
    elif answer.writable:
        assert unhonoured == []
    else:
        # A view is refused outright: only the object kind is honoured.
        assert [report.name for report in unhonoured] == list(REQUESTED_FIELDS[1:])
        assert all(report.reason for report in unhonoured)


def assert_no_return(answer, bulk=False):
    assert answer.writable is True
    assert answer.mechanism is ReturningMechanism.NONE
    assert answer.result is ReturningResult.NONE
    assert answer.columns is ReturningColumns.NONE
    assert answer.scope is ReturningScope.NONE
    assert answer.follow_up is None
    assert answer.reason
    assert_property_reports(answer, bulk=bulk)


def assert_follow_up(answer, *, timing, key_source, bulk=False):
    assert answer.writable is True
    assert answer.mechanism is ReturningMechanism.FOLLOW_UP
    assert answer.result is ReturningResult.ROW
    assert answer.columns is ReturningColumns.ANY
    assert answer.scope is ReturningScope.SINGLE

    plan = answer.follow_up
    assert plan is not None
    assert plan.timing is timing
    assert plan.key_source is key_source
    # The plan is a recipe for one row; the answer's columns and scope say
    # what the mechanism reaches, and the write holds its row locks until
    # commit, so the read follows it unlocked.
    assert plan.lock is FollowUpLock.NONE
    assert_property_reports(answer, bulk=bulk)


def test_protocol_is_satisfied(dialect):
    assert isinstance(dialect, DMLReturningSuggestionSupport)


def test_answer_is_declared_in_the_suggestion_package(dialect):
    method = type(dialect).suggest_dml_returning
    assert method.__module__.endswith("backend.impl.snowflake.suggestion.dml_returning_suggestion")
    assert ".suggestion." in method.__module__


def test_suggestion_mixin_is_the_first_dialect_base(dialect):
    """The backend answer must precede every core mixin that could shadow it."""
    from rhosocial.activerecord.backend.impl.snowflake.suggestion import (
        SnowflakeDMLReturningSuggestionMixin,
    )

    assert type(dialect).__bases__[0] is SnowflakeDMLReturningSuggestionMixin


@pytest.mark.parametrize(
    "operation",
    [DMLOperation.INSERT, DMLOperation.UPDATE, DMLOperation.DELETE],
    ids=["insert", "update", "delete"],
)
@pytest.mark.parametrize(
    "primary_key,natural_key,caller_key",
    [
        (IDENTITY_KEY, False, False),
        (STRING_KEY, False, False),
        (COMPOSITE_KEY, False, False),
        (None, False, False),
        (None, True, False),
        (None, False, True),
        (IDENTITY_KEY, True, True),
    ],
    ids=[
        "identity",
        "string",
        "composite",
        "keyless",
        "keyless-natural",
        "keyless-caller",
        "identity-both-keys",
    ],
)
def test_a_view_is_never_writable(dialect, operation, primary_key, natural_key, caller_key):
    answer = dialect.suggest_dml_returning(
        make_request(
            object_kind=ObjectKind.VIEW,
            primary_key=primary_key,
            natural_key=natural_key,
            caller_key=caller_key,
            operation=operation,
        )
    )
    assert answer.writable is False
    assert answer.mechanism is ReturningMechanism.NONE
    assert answer.result is ReturningResult.NONE
    assert answer.columns is ReturningColumns.NONE
    assert answer.scope is ReturningScope.NONE
    assert answer.follow_up is None
    assert answer.reason
    assert_property_reports(answer, bulk=False)


@pytest.mark.parametrize(
    "primary_key",
    [IDENTITY_KEY, STRING_KEY, COMPOSITE_KEY, None],
    ids=["identity", "string", "composite", "keyless"],
)
def test_an_insert_without_a_caller_or_natural_key_returns_nothing(dialect, primary_key):
    """A generated key cannot be recovered: RESULT_SCAN only shows a row count."""
    answer = dialect.suggest_dml_returning(
        make_request(primary_key=primary_key, operation=DMLOperation.INSERT)
    )
    assert_no_return(answer)


def test_insert_caller_key_reads_back_by_the_primary_key(dialect):
    """BEGIN; INSERT; SELECT by the caller-supplied key; COMMIT."""
    answer = dialect.suggest_dml_returning(make_request(primary_key=STRING_KEY, caller_key=True))
    assert_follow_up(
        answer,
        timing=FollowUpTiming.AFTER_WRITE,
        key_source=FollowUpKeySource.PRIMARY_KEY,
    )


def test_insert_natural_key_reads_back_by_the_natural_key(dialect):
    answer = dialect.suggest_dml_returning(make_request(primary_key=IDENTITY_KEY, natural_key=True))
    assert_follow_up(
        answer,
        timing=FollowUpTiming.AFTER_WRITE,
        key_source=FollowUpKeySource.NATURAL_KEY,
    )


def test_insert_prefers_the_caller_key_over_the_natural_key(dialect):
    answer = dialect.suggest_dml_returning(
        make_request(primary_key=IDENTITY_KEY, natural_key=True, caller_key=True)
    )
    assert_follow_up(
        answer,
        timing=FollowUpTiming.AFTER_WRITE,
        key_source=FollowUpKeySource.PRIMARY_KEY,
    )


def test_a_string_key_without_a_caller_value_has_no_return(dialect):
    """The string key exists but the caller has not supplied it."""
    answer = dialect.suggest_dml_returning(
        make_request(primary_key=STRING_KEY, operation=DMLOperation.INSERT)
    )
    assert_no_return(answer)


@pytest.mark.parametrize("bulk", [False, True], ids=["single", "bulk"])
@pytest.mark.parametrize(
    "operation",
    [DMLOperation.INSERT, DMLOperation.UPDATE],
    ids=["insert", "update"],
)
def test_bulk_does_not_widen_the_follow_up_scope(dialect, operation, bulk):
    """No Snowflake statement returns a batch of written rows.

    The mechanism stays available, but ``scope=SINGLE`` tells a bulk caller it
    must fall back to per-row writes (or refuse the batch).
    """
    answer = dialect.suggest_dml_returning(
        make_request(primary_key=STRING_KEY, caller_key=True, bulk=bulk, operation=operation)
    )
    assert answer.scope is ReturningScope.SINGLE
    assert answer.follow_up is not None
    assert answer.follow_up.timing is FollowUpTiming.AFTER_WRITE
    assert_property_reports(answer, bulk=bulk)


@pytest.mark.parametrize("bulk", [False, True], ids=["single", "bulk"])
def test_bulk_delete_still_returns_nothing(dialect, bulk):
    answer = dialect.suggest_dml_returning(
        make_request(
            primary_key=STRING_KEY,
            caller_key=True,
            bulk=bulk,
            operation=DMLOperation.DELETE,
        )
    )
    assert_no_return(answer, bulk=bulk)


@pytest.mark.parametrize("bulk", [False, True], ids=["single", "bulk"])
def test_bulk_insert_without_a_key_still_returns_nothing(dialect, bulk):
    answer = dialect.suggest_dml_returning(make_request(primary_key=IDENTITY_KEY, bulk=bulk))
    assert_no_return(answer, bulk=bulk)


def test_a_keyless_insert_names_the_routes_that_would_allow_a_read(dialect):
    """The refusal is answerable: supply a key and the same table can be read."""
    answer = dialect.suggest_dml_returning(make_request(primary_key=IDENTITY_KEY))
    assert answer.mechanism is ReturningMechanism.NONE
    assert answer.alternatives == (DMLReturningFallback.SUPPLY_KEY,)
    # Both routes are one mechanism kind; the wording that distinguishes them
    # survived in ``reason``.
    assert "supply a caller key" in answer.reason
    assert "declare a natural key" in answer.reason


def test_update_caller_key_reads_the_row_after_the_write(dialect):
    answer = dialect.suggest_dml_returning(
        make_request(primary_key=STRING_KEY, caller_key=True, operation=DMLOperation.UPDATE)
    )
    assert_follow_up(
        answer,
        timing=FollowUpTiming.AFTER_WRITE,
        key_source=FollowUpKeySource.PRIMARY_KEY,
    )


def test_update_without_a_caller_key_reads_by_the_write_predicate(dialect):
    answer = dialect.suggest_dml_returning(
        make_request(primary_key=IDENTITY_KEY, operation=DMLOperation.UPDATE)
    )
    assert_follow_up(
        answer,
        timing=FollowUpTiming.AFTER_WRITE,
        key_source=FollowUpKeySource.WRITE_PREDICATE,
    )


@pytest.mark.parametrize(
    "caller_key,primary_key",
    [(True, STRING_KEY), (False, IDENTITY_KEY)],
    ids=["caller-key", "write-predicate"],
)
def test_delete_never_offers_a_follow_up(dialect, caller_key, primary_key):
    """A pre-read is the only way, and Snowflake cannot make it stable.

    ``SELECT`` takes no row lock and the engine is READ COMMITTED, so another
    transaction can change the row between the read and the DELETE.  Rather
    than promise a row the delete may not have removed, the answer is no
    mechanism at all.
    """
    answer = dialect.suggest_dml_returning(
        make_request(
            primary_key=primary_key,
            caller_key=caller_key,
            operation=DMLOperation.DELETE,
        )
    )
    assert_no_return(answer)
    assert "row lock" in answer.reason
    assert "READ COMMITTED" in answer.reason
    assert answer.alternatives == (
        DMLReturningFallback.FOLLOW_UP_READ,
        DMLReturningFallback.WRITABLE_OBJECT,
    )
    # The two routes the members name keep their wording in ``reason``.
    assert "read the row before the DELETE" in answer.reason
    assert "copy the row into a caller-owned table" in answer.reason


@pytest.mark.parametrize(
    "operation",
    [DMLOperation.INSERT, DMLOperation.UPDATE],
    ids=["insert", "update"],
)
def test_every_follow_up_shares_the_writes_transaction(dialect, operation):
    answer = dialect.suggest_dml_returning(make_request(caller_key=True, operation=operation))
    assert answer.mechanism is ReturningMechanism.FOLLOW_UP
    # FOLLOW_UP means the read joins the write's transaction; a separate
    # consistency field would only be able to disagree with it.
    assert answer.follow_up is not None
    assert answer.follow_up.timing is FollowUpTiming.AFTER_WRITE
    assert answer.follow_up.lock is FollowUpLock.NONE


@pytest.mark.parametrize(
    "operation",
    [DMLOperation.INSERT, DMLOperation.UPDATE, DMLOperation.DELETE],
    ids=["insert", "update", "delete"],
)
def test_a_non_follow_up_answer_carries_no_recipe(dialect, operation):
    """A keyless INSERT and every DELETE answer without a recipe."""
    answer = dialect.suggest_dml_returning(
        make_request(primary_key=IDENTITY_KEY, operation=operation)
    )
    if answer.mechanism is ReturningMechanism.FOLLOW_UP:
        pytest.skip(f"{operation.value} answers with a follow-up")
    assert answer.follow_up is None


def test_every_answer_uses_a_legal_value(dialect):
    answers = [
        dialect.suggest_dml_returning(make_request(object_kind=ObjectKind.VIEW)),
        dialect.suggest_dml_returning(make_request(primary_key=IDENTITY_KEY)),
        dialect.suggest_dml_returning(make_request(natural_key=True)),
        dialect.suggest_dml_returning(
            make_request(primary_key=STRING_KEY, operation=DMLOperation.DELETE)
        ),
    ]
    for answer in answers:
        assert isinstance(answer, DMLReturningSuggestion)
        assert isinstance(answer.mechanism, ReturningMechanism)
        assert isinstance(answer.result, ReturningResult)
        assert isinstance(answer.columns, ReturningColumns)
        assert isinstance(answer.scope, ReturningScope)
        # ``alternatives`` is a closed vocabulary, never free text.
        assert all(
            isinstance(alternative, DMLReturningFallback) for alternative in answer.alternatives
        )
        if answer.mechanism is ReturningMechanism.FOLLOW_UP:
            assert answer.follow_up is not None
        else:
            assert answer.follow_up is None


ANSWER_CASES = [
    ("view", make_request(object_kind=ObjectKind.VIEW)),
    ("insert-keyless", make_request(primary_key=IDENTITY_KEY)),
    ("insert-key", make_request(primary_key=STRING_KEY, caller_key=True)),
    (
        "update",
        make_request(primary_key=STRING_KEY, caller_key=True, operation=DMLOperation.UPDATE),
    ),
    (
        "delete",
        make_request(primary_key=STRING_KEY, caller_key=True, operation=DMLOperation.DELETE),
    ),
    ("bulk-key", make_request(primary_key=STRING_KEY, caller_key=True, bulk=True)),
]
ANSWER_IDS = [case for case, _ in ANSWER_CASES]


@pytest.mark.parametrize("dml_request", [request for _, request in ANSWER_CASES], ids=ANSWER_IDS)
def test_every_answer_reports_all_six_request_facts(dialect, dml_request):
    """``reportsCover`` holds for any answer: one report per request field."""
    answer = dialect.suggest_dml_returning(dml_request)
    names = [report.name for report in answer.property_reports]
    assert names == list(REQUESTED_FIELDS)
    assert all(isinstance(report.honoured, bool) for report in answer.property_reports)
