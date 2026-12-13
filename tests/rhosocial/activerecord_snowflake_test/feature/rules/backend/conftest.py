# tests/rhosocial/activerecord_snowflake_test/feature/rules/backend/conftest.py
from __future__ import annotations

import importlib

import pytest

from rhosocial.activerecord.testsuite.feature.rules.backend.support import impl_root_of
from rhosocial.activerecord.testsuite.feature.rules.contracts.subject import (
    ExpressionSubject,
    Root,
)
from rhosocial.activerecord.testsuite.feature.rules.contracts.suggestion import (
    SuggestionSubject,
)

IMPL = "rhosocial.activerecord.backend.impl.snowflake"
PREFIX = "Snowflake"


@pytest.fixture
def subject() -> ExpressionSubject:
    """snowflake's namespace, described without spelling its root."""
    expression = importlib.import_module(f"{IMPL}.expression")
    root = impl_root_of(expression)
    return ExpressionSubject(
        label="snowflake",
        roots=(Root("snowflake", root, IMPL),),
        prefix=PREFIX,
        open_package_root=root,
        impl_module_prefix=IMPL,
    )


@pytest.fixture
def registry() -> object:
    """Snowflake's published expression table: core's kinds plus its own."""
    module = importlib.import_module(f"{IMPL}.expression_registry")
    return module.SNOWFLAKE_EXPRESSION_REGISTRY


SUGGESTION_BASELINE = {
    "SUG-01": frozenset(
        {
            "create_table_layout_suggestion.py::state=actions",
            "function_suggestion.py::state=no-protocol",
        }
    ),
    "SUG-02": frozenset(
        {
            "suggestion/function_suggestion.py::no-protocol",
        }
    ),
}


@pytest.fixture
def suggestion_subject() -> SuggestionSubject:
    """This backend's suggestion tree, described by its own package."""
    suggestion = importlib.import_module(f"{IMPL}.suggestion")
    backend = impl_root_of(suggestion)
    label = IMPL.rsplit(".", 1)[-1]
    return SuggestionSubject(label=label, roots=(Root(label, backend, IMPL),))


@pytest.fixture
def suggestion_baseline():
    """This backend's pinned suggestion-shape violations."""
    return SUGGESTION_BASELINE
