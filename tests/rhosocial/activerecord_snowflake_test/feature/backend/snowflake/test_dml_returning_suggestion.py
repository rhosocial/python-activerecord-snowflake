# tests/rhosocial/activerecord_snowflake_test/feature/backend/snowflake/test_dml_returning_suggestion.py
"""Snowflake's INSERT-return suggestion.

Snowflake has no DML ``RETURNING``.  The suggestion can only offer a follow-up
read when some unique key identifies the new row, and it must say that the read
belongs in the same explicit transaction: Snowflake is READ COMMITTED, and a
transaction sees its own writes while a different session does not.
"""

import pytest

from rhosocial.activerecord.backend.impl.snowflake.dialect import SnowflakeDialect
from rhosocial.activerecord.backend.suggestion.definitions import (
    DMLReturningRequest,
    DMLReturningSuggestion,
    ObjectKind,
    PrimaryKeyShape,
    ReturningColumns,
    ReturningConsistency,
    ReturningMechanism,
    ReturningResult,
    ReturningScope,
    ReturningValueType,
)
from rhosocial.activerecord.backend.suggestion.protocols import (
    DMLReturningSuggestionSupport,
)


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
):
    return DMLReturningRequest(
        object_kind=object_kind,
        primary_key=primary_key,
        natural_key=natural_key,
        caller_key=caller_key,
        bulk=bulk,
    )


def assert_no_return(answer):
    assert answer.writable is True
    assert answer.mechanism is ReturningMechanism.NONE
    assert answer.result is ReturningResult.NONE
    assert answer.columns is ReturningColumns.NONE
    assert answer.value_type is ReturningValueType.NONE
    assert answer.scope is ReturningScope.NONE
    assert answer.consistency is ReturningConsistency.NONE


def assert_follow_up(answer):
    assert answer.writable is True
    assert answer.mechanism is ReturningMechanism.FOLLOW_UP
    assert answer.result is ReturningResult.ROW
    assert answer.columns is ReturningColumns.ANY
    assert answer.value_type is ReturningValueType.ANY
    assert answer.scope is ReturningScope.SINGLE
    assert answer.consistency is ReturningConsistency.SAME_TRANSACTION


def test_protocol_is_satisfied(dialect):
    assert isinstance(dialect, DMLReturningSuggestionSupport)


def test_answer_is_declared_in_the_suggestion_package(dialect):
    method = type(dialect).suggest_dml_returning
    assert method.__module__.endswith(
        "backend.impl.snowflake.suggestion.dml_returning_suggestion"
    )
    assert ".suggestion." in method.__module__


def test_suggestion_mixin_is_the_first_dialect_base(dialect):
    """The backend answer must precede every core mixin that could shadow it."""
    from rhosocial.activerecord.backend.impl.snowflake.suggestion import (
        SnowflakeDMLReturningSuggestionMixin,
    )

    assert type(dialect).__bases__[0] is SnowflakeDMLReturningSuggestionMixin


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
def test_a_view_is_never_writable(dialect, primary_key, natural_key, caller_key):
    answer = dialect.suggest_dml_returning(
        make_request(
            object_kind=ObjectKind.VIEW,
            primary_key=primary_key,
            natural_key=natural_key,
            caller_key=caller_key,
        )
    )
    assert answer.writable is False
    assert answer.mechanism is ReturningMechanism.NONE
    assert answer.result is ReturningResult.NONE
    assert answer.columns is ReturningColumns.NONE
    assert answer.value_type is ReturningValueType.NONE
    assert answer.scope is ReturningScope.NONE
    assert answer.consistency is ReturningConsistency.NONE


@pytest.mark.parametrize(
    "primary_key",
    [IDENTITY_KEY, STRING_KEY, COMPOSITE_KEY, None],
    ids=["identity", "string", "composite", "keyless"],
)
def test_a_table_without_a_key_is_writable_but_returns_nothing(dialect, primary_key):
    """A generated key cannot be recovered: RESULT_SCAN only shows a row count."""
    answer = dialect.suggest_dml_returning(make_request(primary_key=primary_key))
    assert_no_return(answer)


def test_natural_key_follows_up_in_the_same_transaction(dialect):
    """BEGIN; INSERT; SELECT by the natural key; COMMIT."""
    answer = dialect.suggest_dml_returning(
        make_request(primary_key=IDENTITY_KEY, natural_key=True)
    )
    assert_follow_up(answer)


def test_caller_supplied_key_follows_up_in_the_same_transaction(dialect):
    answer = dialect.suggest_dml_returning(
        make_request(primary_key=STRING_KEY, caller_key=True)
    )
    assert_follow_up(answer)


def test_a_string_key_without_a_caller_value_has_no_return(dialect):
    """The string key exists but the caller has not supplied it."""
    answer = dialect.suggest_dml_returning(make_request(primary_key=STRING_KEY))
    assert_no_return(answer)


@pytest.mark.parametrize("bulk", [False, True], ids=["single", "bulk"])
def test_bulk_does_not_widen_the_follow_up_scope(dialect, bulk):
    """No Snowflake statement returns a batch of written rows.

    The mechanism stays available, but ``scope=SINGLE`` tells a bulk caller it
    must fall back to per-row writes (or refuse the batch).
    """
    answer = dialect.suggest_dml_returning(
        make_request(primary_key=STRING_KEY, caller_key=True, bulk=bulk)
    )
    assert_follow_up(answer)
    assert answer.scope is ReturningScope.SINGLE


@pytest.mark.parametrize("bulk", [False, True], ids=["single", "bulk"])
def test_bulk_without_a_key_still_returns_nothing(dialect, bulk):
    answer = dialect.suggest_dml_returning(
        make_request(primary_key=IDENTITY_KEY, bulk=bulk)
    )
    assert_no_return(answer)


def test_every_answer_uses_a_legal_value(dialect):
    answers = [
        dialect.suggest_dml_returning(make_request(object_kind=ObjectKind.VIEW)),
        dialect.suggest_dml_returning(make_request(primary_key=IDENTITY_KEY)),
        dialect.suggest_dml_returning(make_request(natural_key=True)),
    ]
    for answer in answers:
        assert isinstance(answer, DMLReturningSuggestion)
        assert isinstance(answer.mechanism, ReturningMechanism)
        assert isinstance(answer.result, ReturningResult)
        assert isinstance(answer.columns, ReturningColumns)
        assert isinstance(answer.value_type, ReturningValueType)
        assert isinstance(answer.scope, ReturningScope)
        assert isinstance(answer.consistency, ReturningConsistency)
