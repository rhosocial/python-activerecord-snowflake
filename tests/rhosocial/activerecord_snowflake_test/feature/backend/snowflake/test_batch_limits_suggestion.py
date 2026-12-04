# tests/rhosocial/activerecord_snowflake_test/feature/backend/snowflake/test_batch_limits_suggestion.py
"""Snowflake's static batch dimensions: no static limit.

Snowflake documents a 1 MB ceiling on query text (including bound values and
batched statements) but no numeric ceiling on bind variables per statement.
That budget is measured in bytes, so it cannot be turned into a static row or
parameter count. The dialect therefore answers all-``None`` and the caller's
batch size stands.

This is a declaration test only: there is no live Snowflake account here, and
fakesnow does not enforce the documented limits, so no chunking behaviour can
be exercised.
"""

import pytest

from rhosocial.activerecord.backend.suggestion import BatchLimitsSuggestion
from rhosocial.activerecord.backend.suggestion.protocols import (
    BatchLimitsSuggestionSupport,
)

from rhosocial.activerecord.backend.impl.snowflake.dialect import SnowflakeDialect


@pytest.fixture
def dialect():
    return SnowflakeDialect(version=(8, 0, 0))


def test_protocol_is_satisfied(dialect):
    assert isinstance(dialect, BatchLimitsSuggestionSupport)


def test_answer_is_declared_in_the_suggestion_package(dialect):
    method = type(dialect).suggest_batch_limits
    assert method.__module__.endswith("suggestion.batch_limits_suggestion")
    assert ".suggestion." in method.__module__


def test_suggestion_mixin_is_a_dialect_base(dialect):
    from rhosocial.activerecord.backend.impl.snowflake.suggestion import (
        SnowflakeBatchLimitsSuggestionMixin,
    )

    assert SnowflakeBatchLimitsSuggestionMixin in type(dialect).__mro__


def test_no_dimension_is_declared(dialect):
    """A byte budget is not a count: every static dimension stays ``None``."""
    answer = dialect.suggest_batch_limits()
    assert isinstance(answer, BatchLimitsSuggestion)
    assert answer.max_rows is None
    assert answer.max_parameters is None
    assert answer.default_rows is None


@pytest.mark.parametrize("parameters_per_row", [0, 1, 3, 7, 100])
def test_rows_per_batch_is_unbounded(dialect, parameters_per_row):
    """With no declared limit the arithmetic stays ``None`` for any row width."""
    assert dialect.suggest_batch_limits().rows_per_batch(parameters_per_row) is None


def test_the_callers_default_batch_size_stands(dialect):
    answer = dialect.suggest_batch_limits()
    for fallback in (1, 100, 10_000):
        assert answer.default_batch_size(fallback) == fallback


def test_the_answer_is_deterministic(dialect):
    assert dialect.suggest_batch_limits() == dialect.suggest_batch_limits()
