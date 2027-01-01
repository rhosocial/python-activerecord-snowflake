# tests/rhosocial/activerecord_snowflake_test/feature/backend/construct/dialect/test_having_without_group_by.py
"""Snowflake HAVING is documented as filtering rows produced by GROUP BY.

The official syntax and usage notes bind HAVING to GROUP BY and do not document
the implicit-single-group (HAVING without GROUP BY) case, so the dialect
refuses until a real-server confirmation proves the shape is accepted.
"""

import pytest

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError
from rhosocial.activerecord.backend.expression import (
    Column,
    ComparisonPredicate,
    GroupByHavingClause,
    Parameter,
    count,
)
from rhosocial.activerecord.backend.impl.snowflake.dialect import SnowflakeDialect


def test_snowflake_rejects_having_without_group_by_until_confirmed():
    dialect = SnowflakeDialect()

    assert dialect.supports_having_without_group_by() is False

    having = ComparisonPredicate(dialect, ">", count(dialect, Column(dialect, "id")), Parameter(dialect, 1))
    with pytest.raises(UnsupportedFeatureError, match="HAVING without GROUP BY"):
        GroupByHavingClause(dialect, group_by=[], having=having)