# tests/rhosocial/activerecord_snowflake_test/feature/rules/backend/conftest.py
from __future__ import annotations

import importlib

import pytest

from rhosocial.activerecord.testsuite.feature.rules.backend.support import impl_root_of
from rhosocial.activerecord.testsuite.feature.rules.contracts.subject import (
    ExpressionSubject,
    Root,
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
