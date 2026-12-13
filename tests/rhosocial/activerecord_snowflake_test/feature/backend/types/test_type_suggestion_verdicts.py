# tests/rhosocial/activerecord_snowflake_test/feature/backend/types/test_type_suggestion_verdicts.py
"""The published/unpublished verdict shared by the type-suggestion triads.

A suggestion table is either published or refused as a whole.  The three
answers must stay distinguishable when a key is absent: ``unlisted`` is a
published table that has no entry, while ``unpublished`` says the table itself
carries no answer and must not be read as a gap in the mapping.
"""

import pytest
from rhosocial.activerecord.backend.suggestion.definitions import (
    ColumnTypeSuggestion,
    DataAdapterSuggestion,
    DataTypeSuggestion,
    SpecificColumnTypeSuggestion,
    SpecificDataAdapterSuggestion,
    SpecificDataTypeSuggestion,
)

from rhosocial.activerecord.backend.impl.snowflake.dialect import SnowflakeDialect

#: Every suggestion value that carries the ``published`` flag.
CATALOGUES = [
    (ColumnTypeSuggestion, lambda: {int: object()}),
    (SpecificColumnTypeSuggestion, lambda: {int: object()}),
    (DataTypeSuggestion, lambda: {int: object()}),
    (SpecificDataTypeSuggestion, lambda: {int: object()}),
    (DataAdapterSuggestion, lambda: {int: (object(), object())}),
    (SpecificDataAdapterSuggestion, lambda: {int: (object(), object())}),
]
IDS = [catalogue.__name__ for catalogue, _ in CATALOGUES]


class Unmodelled:
    """A value family no suggestion table declares here."""


@pytest.fixture
def dialect():
    return SnowflakeDialect(version=(8, 0, 0))


@pytest.mark.parametrize("catalogue,table", CATALOGUES, ids=IDS)
def test_an_unpublished_catalogue_answers_unpublished(catalogue, table):
    """No key can be listed when the table itself is not published."""
    answer = catalogue(table=table(), published=False)
    assert answer.verdict(int) == "unpublished"


@pytest.mark.parametrize("catalogue,table", CATALOGUES, ids=IDS)
def test_a_published_catalogue_lists_present_keys_and_omits_absent_ones(catalogue, table):
    answer = catalogue(table=table())
    assert answer.published is True
    assert answer.verdict(int) == "listed"
    assert answer.verdict(Unmodelled) == "unlisted"


@pytest.mark.parametrize(
    "method",
    [
        "suggest_column_types",
        "suggest_data_types",
    ],
)
def test_the_backend_publishes_its_type_tables(dialect, method):
    """The real answers are published and answer both outcomes honestly."""
    answer = getattr(dialect, method)()
    assert answer.published is True
    assert answer.verdict(int) == "listed"
    assert answer.verdict(Unmodelled) == "unlisted"


@pytest.mark.parametrize(
    "method",
    [
        "suggest_specific_column_types",
        "suggest_specific_data_types",
    ],
)
def test_an_empty_specific_table_is_published_but_lists_nothing(dialect, method):
    answer = getattr(dialect, method)()
    assert answer.published is True
    assert answer.table == {}
    assert answer.verdict(int) == "unlisted"
