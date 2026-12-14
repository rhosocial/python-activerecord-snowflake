# tests/rhosocial/activerecord_snowflake_test/feature/backend/snowflake/test_generated_key_suggestion.py
"""Snowflake's generated-key answer: IDENTITY, a sequence recipe, or a refusal.

Pure construction tests: the dialect is built directly and no connection is
opened. They pin the three published mechanisms, the option reports, and the
sequence plan's request facts.
"""

import pytest

from rhosocial.activerecord.backend.expression.types import IntegerType
from rhosocial.activerecord.backend.impl.snowflake.dialect import SnowflakeDialect
from rhosocial.activerecord.backend.suggestion import (
    GeneratedKeyAction,
    GeneratedKeyOption,
    GeneratedKeyOptions,
    GeneratedKeyOrigin,
    GeneratedKeyPreference,
    GeneratedKeyProperty,
    GeneratedKeyRequest,
    GeneratedKeySuggestion,
    GeneratedMechanism,
    SuggestionAnswerStatus,
    SuggestionValueState,
)


@pytest.fixture
def dialect():
    return SnowflakeDialect(version=(8, 0, 0))


def _request(**kwargs):
    return GeneratedKeyRequest(default_type=IntegerType(), **kwargs)


def test_any_answers_the_documented_identity_column(dialect):
    answer = dialect.suggest_generated_key(_request())
    assert isinstance(answer, GeneratedKeySuggestion)
    assert answer.status is SuggestionAnswerStatus.SATISFIED
    assert answer.state is SuggestionValueState.VALUED
    assert answer.mechanism is GeneratedMechanism.IDENTITY
    assert answer.origin is GeneratedKeyOrigin.NATIVE
    assert answer.action is GeneratedKeyAction.GENERATE
    assert answer.clause is not None


def test_an_identity_preference_is_honoured(dialect):
    answer = dialect.suggest_generated_key(
        _request(preference=GeneratedKeyPreference.IDENTITY)
    )
    assert answer.mechanism is GeneratedMechanism.IDENTITY
    assert answer.status is SuggestionAnswerStatus.SATISFIED


def test_a_sequence_preference_answers_a_recipe_not_a_clause(dialect):
    answer = dialect.suggest_generated_key(
        _request(
            preference=GeneratedKeyPreference.SEQUENCE,
            namespace="analytics",
            owner="events.id",
        )
    )
    assert answer.mechanism is GeneratedMechanism.SEQUENCE
    assert answer.action is GeneratedKeyAction.NO_ACTION
    assert answer.clause is None
    assert answer.sequence is not None
    assert answer.sequence.create is True
    assert answer.sequence.schema == "analytics"
    # OWNED BY has no Snowflake spelling, so the plan never carries an owner.
    assert answer.sequence.owned_by is None
    assert dialect.supports_sequence_owned_by() is False


@pytest.mark.parametrize(
    "preference",
    [GeneratedKeyPreference.AUTO_INCREMENT, GeneratedKeyPreference.SERIAL],
)
def test_an_unspellable_preference_is_refused_never_substituted(dialect, preference):
    answer = dialect.suggest_generated_key(_request(preference=preference))
    assert answer.status is SuggestionAnswerStatus.REFUSED
    assert answer.state is SuggestionValueState.ABSENT
    assert answer.mechanism is GeneratedMechanism.NONE
    assert answer.action is GeneratedKeyAction.UNSUPPORTED
    assert answer.clause is None
    assert answer.alternatives
    assert answer.reason
    assert GeneratedMechanism.IDENTITY in answer.alternatives
    # Every named alternative is answerable when asked for directly.
    for mechanism in answer.alternatives:
        direct = dialect.suggest_generated_key(
            _request(preference=GeneratedKeyPreference(mechanism.value))
        )
        assert direct.status is SuggestionAnswerStatus.SATISFIED, mechanism


def test_options_the_identity_grammar_lacks_are_reported(dialect):
    answer = dialect.suggest_generated_key(
        _request(options=GeneratedKeyOptions(minvalue=1, start=1))
    )
    reports = {report.name: report for report in answer.options}
    assert set(reports) == {GeneratedKeyOption.MINVALUE, GeneratedKeyOption.START}
    assert reports[GeneratedKeyOption.START].honoured is True
    assert reports[GeneratedKeyOption.MINVALUE].honoured is False
    assert reports[GeneratedKeyOption.MINVALUE].reason


def test_property_reports_cover_the_request(dialect):
    requested = (
        GeneratedKeyProperty.PREFERENCE,
        GeneratedKeyProperty.OPTIONS,
        GeneratedKeyProperty.SEQUENCE,
        GeneratedKeyProperty.STORAGE_TYPE,
    )
    answer = dialect.suggest_generated_key(_request(requested=requested))
    assert {report.name for report in answer.property_reports} == {
        item.value for item in requested
    }


class _RenderingSpy:
    """A data-type stand-in that explodes if the suggestion renders it."""

    def to_sql(self, *args, **kwargs):
        raise AssertionError("the suggestion must not render default_type")


def test_the_default_type_is_inspected_never_rendered(dialect):
    answer = dialect.suggest_generated_key(
        GeneratedKeyRequest(default_type=_RenderingSpy())
    )
    assert isinstance(answer, GeneratedKeySuggestion)
