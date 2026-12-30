# tests/rhosocial/activerecord_snowflake_test/feature/backend/dialect/test_merge_statement.py
"""Tests for Snowflake's MERGE formatter.

Snowflake's branches are ``WHEN MATCHED [AND cond] THEN UPDATE SET | DELETE``
and ``WHEN NOT MATCHED [AND cond] THEN INSERT``. There is no BY TARGET /
BY SOURCE qualification and no DO NOTHING. Pure construction -- no database.
Each test constructs the MERGE node and its actions at the use site.
"""

import pytest

from rhosocial.activerecord.backend.dialect import UnsupportedFeatureError
from rhosocial.activerecord.backend.expression import (
    Column,
    ComparisonPredicate,
    InsertStatement,
    MergeAction,
    MergeActionType,
    MergeStatement,
    OnConflictClause,
    Parameter,
    ValuesSource,
)
from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.expression.sources import NamedRelationRef
from rhosocial.activerecord.backend.impl.snowflake.dialect import SnowflakeDialect


@pytest.fixture
def dialect():
    return SnowflakeDialect(version=(8, 0, 0))


class TestSnowflakeMergeCapabilities:
    def test_merge_parts(self, dialect):
        assert dialect.supports_merge() is True
        assert dialect.supports_merge_statement() is True
        assert dialect.supports_merge_do_nothing() is False
        assert dialect.supports_merge_when_not_matched_by_source() is False
        assert dialect.supports_on_conflict_clause() is False


class TestSnowflakeMergeRendering:
    def test_matched_update_with_condition(self, dialect):
        action = MergeAction(
            dialect,
            MergeActionType.UPDATE,
            assignments={"NAME": Column(dialect, "NAME", "SRC")},
        )
        action.condition = ComparisonPredicate(
            dialect, ">", Column(dialect, "QTY", "SRC"), Parameter(dialect, 0)
        )
        sql, params = MergeStatement(
            dialect,
            target_table=Table(dialect, "tgt"),
            source=NamedRelationRef(dialect, Table(dialect, "src")),
            on_condition=ComparisonPredicate(
                dialect, "=", Column(dialect, "id", "TGT"), Column(dialect, "id", "SRC")
            ),
            when_matched=[action],
        ).to_sql()
        assert sql == (
            'MERGE INTO "tgt" USING "src" ON "TGT"."id" = "SRC"."id" '
            'WHEN MATCHED AND "SRC"."QTY" > %s THEN UPDATE SET "NAME" = "SRC"."NAME"'
        )
        assert params == (0,)

    def test_matched_delete(self, dialect):
        sql, params = MergeStatement(
            dialect,
            target_table=Table(dialect, "tgt"),
            source=NamedRelationRef(dialect, Table(dialect, "src")),
            on_condition=ComparisonPredicate(
                dialect, "=", Column(dialect, "id", "TGT"), Column(dialect, "id", "SRC")
            ),
            when_matched=[MergeAction(dialect, MergeActionType.DELETE)],
        ).to_sql()
        assert sql == (
            'MERGE INTO "tgt" USING "src" ON "TGT"."id" = "SRC"."id" '
            "WHEN MATCHED THEN DELETE"
        )
        assert params == ()

    def test_not_matched_insert(self, dialect):
        action = MergeAction(
            dialect,
            MergeActionType.INSERT,
            assignments={
                "ID": Column(dialect, "ID", "SRC"),
                "NAME": Column(dialect, "NAME", "SRC"),
            },
        )
        sql, params = MergeStatement(
            dialect,
            target_table=Table(dialect, "tgt"),
            source=NamedRelationRef(dialect, Table(dialect, "src")),
            on_condition=ComparisonPredicate(
                dialect, "=", Column(dialect, "id", "TGT"), Column(dialect, "id", "SRC")
            ),
            when_not_matched=[action],
        ).to_sql()
        assert sql == (
            'MERGE INTO "tgt" USING "src" ON "TGT"."id" = "SRC"."id" '
            'WHEN NOT MATCHED THEN INSERT ("ID", "NAME") VALUES ("SRC"."ID", "SRC"."NAME")'
        )
        assert params == ()

    def test_not_matched_insert_with_condition(self, dialect):
        action = MergeAction(
            dialect,
            MergeActionType.INSERT,
            assignments={"ID": Column(dialect, "ID", "SRC")},
        )
        action.condition = ComparisonPredicate(
            dialect, ">", Column(dialect, "QTY", "SRC"), Parameter(dialect, 0)
        )
        sql, params = MergeStatement(
            dialect,
            target_table=Table(dialect, "tgt"),
            source=NamedRelationRef(dialect, Table(dialect, "src")),
            on_condition=ComparisonPredicate(
                dialect, "=", Column(dialect, "id", "TGT"), Column(dialect, "id", "SRC")
            ),
            when_not_matched=[action],
        ).to_sql()
        assert sql == (
            'MERGE INTO "tgt" USING "src" ON "TGT"."id" = "SRC"."id" '
            'WHEN NOT MATCHED AND "SRC"."QTY" > %s '
            'THEN INSERT ("ID") VALUES ("SRC"."ID")'
        )
        assert params == (0,)


class TestSnowflakeMergeRefusals:
    def test_by_source_is_refused(self, dialect):
        with pytest.raises(UnsupportedFeatureError, match="no WHEN NOT MATCHED BY SOURCE"):
            MergeStatement(
                dialect,
                target_table=Table(dialect, "tgt"),
                source=NamedRelationRef(dialect, Table(dialect, "src")),
                on_condition=ComparisonPredicate(
                    dialect, "=", Column(dialect, "id", "TGT"), Column(dialect, "id", "SRC")
                ),
                when_not_matched_by_source=[
                    MergeAction(dialect, MergeActionType.DELETE)
                ],
            ).to_sql()

    def test_do_nothing_is_refused(self, dialect):
        with pytest.raises(UnsupportedFeatureError, match="no DO NOTHING action"):
            MergeStatement(
                dialect,
                target_table=Table(dialect, "tgt"),
                source=NamedRelationRef(dialect, Table(dialect, "src")),
                on_condition=ComparisonPredicate(
                    dialect, "=", Column(dialect, "id", "TGT"), Column(dialect, "id", "SRC")
                ),
                when_matched=[MergeAction(dialect, MergeActionType.DO_NOTHING)],
            ).to_sql()

    def test_matched_insert_is_refused(self, dialect):
        with pytest.raises(UnsupportedFeatureError, match="WHEN MATCHED branch accepts only"):
            MergeStatement(
                dialect,
                target_table=Table(dialect, "tgt"),
                source=NamedRelationRef(dialect, Table(dialect, "src")),
                on_condition=ComparisonPredicate(
                    dialect, "=", Column(dialect, "id", "TGT"), Column(dialect, "id", "SRC")
                ),
                when_matched=[
                    MergeAction(
                        dialect,
                        MergeActionType.INSERT,
                        assignments={"ID": Column(dialect, "ID", "SRC")},
                    )
                ],
            ).to_sql()

    def test_not_matched_update_is_refused(self, dialect):
        with pytest.raises(UnsupportedFeatureError, match="WHEN NOT MATCHED branch accepts only"):
            MergeStatement(
                dialect,
                target_table=Table(dialect, "tgt"),
                source=NamedRelationRef(dialect, Table(dialect, "src")),
                on_condition=ComparisonPredicate(
                    dialect, "=", Column(dialect, "id", "TGT"), Column(dialect, "id", "SRC")
                ),
                when_not_matched=[
                    MergeAction(
                        dialect,
                        MergeActionType.UPDATE,
                        assignments={"NAME": Column(dialect, "NAME", "SRC")},
                    )
                ],
            ).to_sql()

    def test_not_matched_delete_is_refused(self, dialect):
        with pytest.raises(UnsupportedFeatureError, match="WHEN NOT MATCHED branch accepts only"):
            MergeStatement(
                dialect,
                target_table=Table(dialect, "tgt"),
                source=NamedRelationRef(dialect, Table(dialect, "src")),
                on_condition=ComparisonPredicate(
                    dialect, "=", Column(dialect, "id", "TGT"), Column(dialect, "id", "SRC")
                ),
                when_not_matched=[MergeAction(dialect, MergeActionType.DELETE)],
            ).to_sql()

    def test_on_conflict_clause_is_refused(self, dialect):
        source = ValuesSource(dialect, values_list=[[Parameter(dialect, 1)]])
        expr = InsertStatement(
            dialect,
            into=Table(dialect, "users"),
            source=source,
            on_conflict=OnConflictClause(dialect, ["id"], do_nothing=True),
        )
        with pytest.raises(UnsupportedFeatureError, match="does not support ON CONFLICT"):
            expr.to_sql()
