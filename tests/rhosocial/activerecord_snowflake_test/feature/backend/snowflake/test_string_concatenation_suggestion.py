# tests/rhosocial/activerecord_snowflake_test/feature/backend/snowflake/test_string_concatenation_suggestion.py
"""Snowflake joins text with ``||``; a function request is not silently swapped.

Pure construction tests: the dialect is built directly and no connection is
opened.
"""

import pytest

from rhosocial.activerecord.backend.impl.snowflake.dialect import SnowflakeDialect
from rhosocial.activerecord.backend.suggestion import (
    ConcatenationMechanism,
    ConcatenationProperty,
    SuggestionAnswerStatus,
    StringConcatenationRequest,
)


@pytest.fixture
def dialect():
    return SnowflakeDialect(version=(8, 0, 0))


def test_the_default_mechanism_is_the_operator(dialect):
    answer = dialect.suggest_string_concatenation(StringConcatenationRequest())
    assert answer.status is SuggestionAnswerStatus.SATISFIED
    assert answer.mechanism is ConcatenationMechanism.OPERATOR
    assert answer.function is None


def test_the_operator_preference_is_honoured(dialect):
    answer = dialect.suggest_string_concatenation(
        StringConcatenationRequest(
            preferred=ConcatenationMechanism.OPERATOR, strict=True
        )
    )
    assert answer.mechanism is ConcatenationMechanism.OPERATOR


def test_a_strict_function_preference_is_refused_with_the_operator(dialect):
    answer = dialect.suggest_string_concatenation(
        StringConcatenationRequest(
            preferred=ConcatenationMechanism.FUNCTION, strict=True
        )
    )
    assert answer.status is SuggestionAnswerStatus.REFUSED
    assert answer.mechanism is None
    assert answer.alternatives == (ConcatenationMechanism.OPERATOR,)
    assert answer.reason


def test_a_lenient_function_preference_leaves_a_trace(dialect):
    answer = dialect.suggest_string_concatenation(
        StringConcatenationRequest(
            preferred=ConcatenationMechanism.FUNCTION,
            strict=False,
            requested=(ConcatenationProperty.MECHANISM,),
        )
    )
    assert answer.status is SuggestionAnswerStatus.SATISFIED
    assert answer.mechanism is None
    report = {item.name: item for item in answer.property_reports}["mechanism"]
    assert report.honoured is False
