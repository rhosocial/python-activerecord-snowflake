# tests/rhosocial/activerecord_snowflake_test/feature/backend/types/test_type_suggestion_verdicts.py
"""The status/state verdict shared by the type-suggestion triads.

A suggestion table answers each key with an entry; ``verdict()`` projects that
entry to the shared ``(status, state)`` pair. A key absent from the table is a
``satisfied/absent`` answer -- the table simply has no entry -- never a private
"unpublished" word.
"""

import pytest
from rhosocial.activerecord.backend.suggestion.definitions import (
    ColumnTypeEntry,
    ColumnTypeRequest,
    ColumnTypeSuggestion,
    DataAdapterEntry,
    DataAdapterSuggestion,
    DataTypeEntry,
    DataTypeSuggestion,
    SuggestionAnswerStatus,
    SuggestionValueState,
)
from rhosocial.activerecord.backend.suggestion.definitions.column_types import (
    SpecificColumnTypeRequest,
)
from rhosocial.activerecord.backend.suggestion.definitions.data_types import (
    SpecificDataTypeRequest,
)

from rhosocial.activerecord.backend.impl.snowflake.dialect import SnowflakeDialect


class Unmodelled:
    """A value family no suggestion table declares here."""


@pytest.fixture
def dialect():
    return SnowflakeDialect(version=(8, 0, 0))


def test_a_column_table_projects_each_entry_and_an_unlisted_key():
    answer = ColumnTypeSuggestion.from_table(
        {int: ColumnTypeEntry.valued(object)}, ColumnTypeRequest()
    )
    assert answer.verdict(int) == (
        SuggestionAnswerStatus.SATISFIED,
        SuggestionValueState.VALUED,
    )
    assert answer.verdict(Unmodelled) == (
        SuggestionAnswerStatus.SATISFIED,
        SuggestionValueState.ABSENT,
    )


def test_a_data_type_table_projects_each_entry_and_an_unlisted_key():
    answer = DataTypeSuggestion(
        SuggestionAnswerStatus.SATISFIED,
        SuggestionValueState.VALUED,
        {int: DataTypeEntry.valued(object)},
    )
    assert answer.verdict(int) == (
        SuggestionAnswerStatus.SATISFIED,
        SuggestionValueState.VALUED,
    )
    assert answer.verdict(Unmodelled) == (
        SuggestionAnswerStatus.SATISFIED,
        SuggestionValueState.ABSENT,
    )


def test_an_adapter_table_projects_each_entry_and_an_unlisted_key():
    answer = DataAdapterSuggestion(
        SuggestionAnswerStatus.SATISFIED,
        SuggestionValueState.VALUED,
        {int: DataAdapterEntry.valued(object(), str)},
    )
    assert answer.verdict(int) == (
        SuggestionAnswerStatus.SATISFIED,
        SuggestionValueState.VALUED,
    )
    assert answer.verdict(Unmodelled) == (
        SuggestionAnswerStatus.SATISFIED,
        SuggestionValueState.ABSENT,
    )


@pytest.mark.parametrize(
    "method",
    [
        "suggest_column_types",
        "suggest_data_types",
    ],
)
def test_the_backend_answers_framework_keys_and_omits_unmodelled_ones(dialect, method):
    """The real answers list int and answer an unmodelled family as absent."""
    answer = getattr(dialect, method)()
    assert answer.verdict(int) == (
        SuggestionAnswerStatus.SATISFIED,
        SuggestionValueState.VALUED,
    )
    assert answer.verdict(Unmodelled) == (
        SuggestionAnswerStatus.SATISFIED,
        SuggestionValueState.ABSENT,
    )


@pytest.mark.parametrize(
    "method",
    [
        "suggest_specific_column_types",
        "suggest_specific_data_types",
    ],
)
def test_an_empty_specific_table_lists_nothing(dialect, method):
    answer = getattr(dialect, method)()
    assert answer.table == {}
    assert answer.verdict(int) == (
        SuggestionAnswerStatus.SATISFIED,
        SuggestionValueState.ABSENT,
    )


def test_the_specific_tables_are_reached_through_their_own_requests(dialect):
    assert (
        dialect.suggest_specific_column_types(SpecificColumnTypeRequest()).table == {}
    )
    assert dialect.suggest_specific_data_types(SpecificDataTypeRequest()).table == {}
