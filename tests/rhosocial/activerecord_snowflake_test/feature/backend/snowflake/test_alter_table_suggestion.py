# tests/rhosocial/activerecord_snowflake_test/feature/backend/snowflake/test_alter_table_suggestion.py
"""Snowflake's ALTER TABLE suggestion: a complete payload or a refusal.

These tests are offline: each one builds an ``AlterTableRequest`` from core's
expression nodes and reads the suggestion the dialect returns.  A satisfying
answer must be ``SATISFIED / VALUED`` and carry one expression per step, so the
consumer never has to finish a chain the backend did not build.

Refusals are checked just as closely: they must be ``REFUSED / ABSENT``, name a
``ChangePointFallback`` route and explain why the engine has no spelling for
the requested object kind.
"""

import pytest

from rhosocial.activerecord.backend.expression import (
    Column,
    ComparisonPredicate,
    Parameter,
)
from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.expression.statements import (
    ColumnConstraint,
    ColumnDefaultConstraint,
    ColumnDefinition,
    ColumnNotNullConstraint,
    ColumnNullableConstraint,
    ColumnUniqueConstraint,
    TableCheckConstraint,
    TableConstraint,
    TableForeignKeyConstraint,
    TablePrimaryKeyConstraint,
    TableUniqueConstraint,
)
from rhosocial.activerecord.backend.expression.types import DataType
from rhosocial.activerecord.backend.impl.snowflake.dialect import SnowflakeDialect
from rhosocial.activerecord.backend.suggestion import (
    AlterStepRole,
    AlterTableProperty,
    AlterTableRequest,
    ChangePointFallback,
    ColumnChangeShape,
    CommentChangeShape,
    CommentTarget,
    ConstraintChangeShape,
    ConstraintKind,
    IndexChangeShape,
    SequenceChangeShape,
    SuggestionAnswerStatus,
    SuggestionValueState,
    TableAdvisory,
    TableObjectOperation,
    TableOptionsChangeShape,
)


@pytest.fixture
def dialect():
    return SnowflakeDialect(version=(8, 0, 0))


def _table(dialect):
    return Table(dialect, "t")


def _column(dialect, name, sql_type, *branches):
    return ColumnDefinition(
        dialect,
        name,
        DataType.as_type(dialect, sql_type),
        constraints=[ColumnConstraint(dialect, branch=branch) for branch in branches],
    )


def _unique(dialect, columns, name=None):
    return TableConstraint(dialect, branch=TableUniqueConstraint(dialect, list(columns)), name=name)


def _foreign_key(dialect, columns, name=None):
    return TableConstraint(
        dialect,
        branch=TableForeignKeyConstraint(dialect, list(columns), (Table(dialect, "users"), ["id"])),
        name=name,
    )


def _check(dialect, name=None):
    return TableConstraint(
        dialect,
        branch=TableCheckConstraint(
            dialect,
            ComparisonPredicate(
                dialect, "=", Column(dialect, "age"), Parameter(dialect, 0, inline=True)
            ),
        ),
        name=name,
    )


def _sql(answer):
    return [statement.to_sql()[0] for statement in answer.statements]


def _assert_valued(answer):
    assert answer.status is SuggestionAnswerStatus.SATISFIED
    assert answer.state is SuggestionValueState.VALUED
    assert answer.is_actionable
    assert len(answer.statements) == len(answer.steps)
    assert all(step.statement is not None for step in answer.steps)


def _assert_refused(answer, alternatives, reason_fragment):
    assert answer.status is SuggestionAnswerStatus.REFUSED
    assert answer.state is SuggestionValueState.ABSENT
    assert answer.steps == ()
    assert answer.alternatives == alternatives
    assert reason_fragment in answer.reason
    assert answer.property_reports


# ---------------------------------------------------------------------------
# Columns: add / drop / rename / modify
# ---------------------------------------------------------------------------


def test_add_column_with_not_null_and_default_is_valued(dialect):
    column = _column(
        dialect,
        "email",
        "VARCHAR(100)",
        ColumnNotNullConstraint(dialect),
        ColumnDefaultConstraint(dialect, "none"),
    )
    request = AlterTableRequest(
        table=_table(dialect),
        columns=(ColumnChangeShape("email", TableObjectOperation.CREATE, new_declaration=column),),
        requested=(AlterTableProperty.COLUMNS,),
    )

    answer = dialect.suggest_alter_table(request)

    _assert_valued(answer)
    assert _sql(answer) == [
        'ALTER TABLE "t" ADD COLUMN "email" VARCHAR(100) NOT NULL DEFAULT \'none\''
    ]
    assert answer.steps[0].role is AlterStepRole.ADD_COLUMN


def test_drop_column_is_valued(dialect):
    request = AlterTableRequest(
        table=_table(dialect),
        columns=(ColumnChangeShape("old", TableObjectOperation.DROP),),
        requested=(AlterTableProperty.COLUMNS,),
    )

    answer = dialect.suggest_alter_table(request)

    _assert_valued(answer)
    assert _sql(answer) == ['ALTER TABLE "t" DROP COLUMN "old"']
    assert answer.steps[0].role is AlterStepRole.DROP_COLUMN


def test_rename_column_is_valued(dialect):
    request = AlterTableRequest(
        table=_table(dialect),
        columns=(ColumnChangeShape("old", TableObjectOperation.RENAME, new_name="new"),),
        requested=(AlterTableProperty.COLUMNS,),
    )

    answer = dialect.suggest_alter_table(request)

    _assert_valued(answer)
    assert _sql(answer) == ['ALTER TABLE "t" RENAME COLUMN "old" TO "new"']
    assert answer.steps[0].role is AlterStepRole.RENAME_COLUMN


@pytest.mark.parametrize(
    "old_type,old_branches,new_type,new_branches,expected",
    [
        (
            "NUMBER(10,2)",
            (),
            "NUMBER(18,2)",
            (),
            'ALTER TABLE "t" MODIFY COLUMN "col" NUMBER(18,2)',
        ),
        (
            "VARCHAR(10)",
            (ColumnNullableConstraint,),
            "VARCHAR(10)",
            (ColumnNotNullConstraint,),
            'ALTER TABLE "t" MODIFY COLUMN "col" VARCHAR(10) NOT NULL',
        ),
        (
            "VARCHAR(10)",
            (ColumnNotNullConstraint,),
            "VARCHAR(10)",
            (ColumnNullableConstraint,),
            'ALTER TABLE "t" MODIFY COLUMN "col" VARCHAR(10) NULL',
        ),
        (
            "VARCHAR(10)",
            (ColumnDefaultConstraint,),
            "VARCHAR(10)",
            (ColumnDefaultConstraint,),
            'ALTER TABLE "t" MODIFY COLUMN "col" VARCHAR(10) DEFAULT \'active\'',
        ),
    ],
    ids=["type", "set-not-null", "drop-not-null", "default"],
)
def test_modify_column_type_nullability_and_default_are_valued(
    dialect, old_type, old_branches, new_type, new_branches, expected
):
    def branch(branch_class, value):
        if branch_class is ColumnNullableConstraint:
            return ColumnNullableConstraint(dialect)
        if branch_class is ColumnNotNullConstraint:
            return ColumnNotNullConstraint(dialect)
        return ColumnDefaultConstraint(dialect, value)

    request = AlterTableRequest(
        table=_table(dialect),
        columns=(
            ColumnChangeShape(
                "col",
                TableObjectOperation.ALTER,
                old_declaration=_column(
                    dialect,
                    "col",
                    old_type,
                    *[branch(item, "old") for item in old_branches],
                ),
                new_declaration=_column(
                    dialect,
                    "col",
                    new_type,
                    *[branch(item, "active") for item in new_branches],
                ),
            ),
        ),
        requested=(AlterTableProperty.COLUMNS,),
    )

    answer = dialect.suggest_alter_table(request)

    _assert_valued(answer)
    assert _sql(answer) == [expected]
    assert answer.steps[0].role is AlterStepRole.MODIFY_COLUMN


def test_backfill_modify_is_valued_but_requires_data(dialect):
    request = AlterTableRequest(
        table=_table(dialect),
        columns=(
            ColumnChangeShape(
                "col",
                TableObjectOperation.ALTER,
                old_declaration=_column(dialect, "col", "NUMBER(18,2)"),
                new_declaration=_column(dialect, "col", "NUMBER(10,2)"),
                data_change=True,
            ),
        ),
        requested=(AlterTableProperty.COLUMNS,),
    )

    answer = dialect.suggest_alter_table(request)

    _assert_valued(answer)
    assert answer.requires_data is True
    assert answer.missing_data is True
    assert answer.is_complete is False


def test_modify_column_with_a_new_key_constraint_is_refused(dialect):
    """``MODIFY COLUMN`` carries type/nullability/default only."""
    request = AlterTableRequest(
        table=_table(dialect),
        columns=(
            ColumnChangeShape(
                "email",
                TableObjectOperation.ALTER,
                old_declaration=_column(dialect, "email", "VARCHAR(100)"),
                new_declaration=_column(
                    dialect,
                    "email",
                    "VARCHAR(100)",
                    ColumnUniqueConstraint(dialect),
                ),
            ),
        ),
        requested=(AlterTableProperty.COLUMNS,),
    )

    answer = dialect.suggest_alter_table(request)

    _assert_refused(answer, (ChangePointFallback.MIGRATION,), "MODIFY COLUMN")


# ---------------------------------------------------------------------------
# Comments
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "shape,expected",
    [
        (
            CommentChangeShape(CommentTarget.TABLE, TableObjectOperation.ALTER, new_text="hello"),
            "COMMENT ON TABLE \"t\" IS 'hello'",
        ),
        (
            CommentChangeShape(
                CommentTarget.TABLE,
                TableObjectOperation.ALTER,
                old_text="hello",
                clear=True,
            ),
            'COMMENT ON TABLE "t" IS NULL',
        ),
        (
            CommentChangeShape(
                CommentTarget.COLUMN,
                TableObjectOperation.ALTER,
                column="email",
                new_text="who",
            ),
            'COMMENT ON COLUMN "t"."email" IS \'who\'',
        ),
        (
            CommentChangeShape(
                CommentTarget.COLUMN,
                TableObjectOperation.ALTER,
                column="email",
                old_text="who",
            ),
            'COMMENT ON COLUMN "t"."email" IS NULL',
        ),
    ],
    ids=["table-set", "table-clear", "column-set", "column-clear"],
)
def test_comment_changes_are_comment_on_statements(dialect, shape, expected):
    request = AlterTableRequest(
        table=_table(dialect),
        comments=(shape,),
        requested=(AlterTableProperty.COMMENTS,),
    )

    answer = dialect.suggest_alter_table(request)

    _assert_valued(answer)
    assert _sql(answer) == [expected]
    assert answer.steps[0].role is AlterStepRole.COMMENT


# ---------------------------------------------------------------------------
# Constraints
# ---------------------------------------------------------------------------


def test_unique_constraint_addition_is_valued(dialect):
    declaration = _unique(dialect, ["email"], name="uq_email")
    request = AlterTableRequest(
        table=_table(dialect),
        constraints=(
            ConstraintChangeShape(
                ConstraintKind.UNIQUE,
                TableObjectOperation.CREATE,
                name="uq_email",
                columns=("email",),
                declaration=declaration,
            ),
        ),
        requested=(AlterTableProperty.CONSTRAINTS,),
    )

    answer = dialect.suggest_alter_table(request)

    _assert_valued(answer)
    assert _sql(answer) == ['ALTER TABLE "t" ADD CONSTRAINT "uq_email" UNIQUE ("email")']
    assert answer.steps[0].role is AlterStepRole.ADD_CONSTRAINT


def test_unique_constraint_removal_uses_the_by_kind_form(dialect):
    declaration = _unique(dialect, ["email"], name="uq_email")
    request = AlterTableRequest(
        table=_table(dialect),
        constraints=(
            ConstraintChangeShape(
                ConstraintKind.UNIQUE,
                TableObjectOperation.DROP,
                name="uq_email",
                columns=("email",),
                old_declaration=declaration,
            ),
        ),
        requested=(AlterTableProperty.CONSTRAINTS,),
    )

    answer = dialect.suggest_alter_table(request)

    _assert_valued(answer)
    assert _sql(answer) == ['ALTER TABLE "t" DROP UNIQUE ("email")']


def test_foreign_key_removal_uses_the_dependent_role(dialect):
    declaration = _foreign_key(dialect, ["user_id"], name="fk_user")
    request = AlterTableRequest(
        table=_table(dialect),
        constraints=(
            ConstraintChangeShape(
                ConstraintKind.FOREIGN_KEY,
                TableObjectOperation.DROP,
                name="fk_user",
                columns=("user_id",),
                references="users(id)",
                old_declaration=declaration,
            ),
        ),
        requested=(AlterTableProperty.CONSTRAINTS,),
    )

    answer = dialect.suggest_alter_table(request)

    _assert_valued(answer)
    assert _sql(answer) == ['ALTER TABLE "t" DROP FOREIGN KEY ("user_id")']
    assert answer.steps[0].role is AlterStepRole.DROP_DEPENDENT_CONSTRAINT


def test_named_check_removal_uses_the_name_form(dialect):
    declaration = _check(dialect, name="ck_age")
    request = AlterTableRequest(
        table=_table(dialect),
        constraints=(
            ConstraintChangeShape(
                ConstraintKind.CHECK,
                TableObjectOperation.DROP,
                name="ck_age",
                old_declaration=declaration,
            ),
        ),
        requested=(AlterTableProperty.CONSTRAINTS,),
    )

    answer = dialect.suggest_alter_table(request)

    _assert_valued(answer)
    assert _sql(answer) == ['ALTER TABLE "t" DROP CONSTRAINT "ck_age"']


def test_unnamed_check_removal_is_refused(dialect):
    request = AlterTableRequest(
        table=_table(dialect),
        constraints=(
            ConstraintChangeShape(
                ConstraintKind.CHECK,
                TableObjectOperation.DROP,
                old_declaration=_check(dialect),
            ),
        ),
        requested=(AlterTableProperty.CONSTRAINTS,),
    )

    answer = dialect.suggest_alter_table(request)

    _assert_refused(
        answer,
        (ChangePointFallback.REBUILD, ChangePointFallback.SUPPLY_FIELD),
        "no name and no kind/column list",
    )


def test_adding_a_check_is_refused(dialect):
    request = AlterTableRequest(
        table=_table(dialect),
        constraints=(
            ConstraintChangeShape(
                ConstraintKind.CHECK,
                TableObjectOperation.CREATE,
                name="ck_age",
                declaration=_check(dialect, name="ck_age"),
            ),
        ),
        requested=(AlterTableProperty.CONSTRAINTS,),
    )

    answer = dialect.suggest_alter_table(request)

    _assert_refused(answer, (ChangePointFallback.REBUILD,), "ENABLE NOVALIDATE")


def test_constraint_rename_is_refused(dialect):
    declaration = _unique(dialect, ["email"], name="uq_email")
    request = AlterTableRequest(
        table=_table(dialect),
        constraints=(
            ConstraintChangeShape(
                ConstraintKind.UNIQUE,
                TableObjectOperation.RENAME,
                name="uq_email",
                columns=("email",),
                old_declaration=declaration,
                new_name="uq_mail",
            ),
        ),
        requested=(AlterTableProperty.CONSTRAINTS,),
    )

    answer = dialect.suggest_alter_table(request)

    _assert_refused(answer, (ChangePointFallback.OTHER_CLAUSE,), "RENAME CONSTRAINT")


def test_primary_key_change_drops_then_adds(dialect):
    old = TableConstraint(dialect, branch=TablePrimaryKeyConstraint(dialect, ["id"]), name="pk_t")
    new = TableConstraint(
        dialect, branch=TablePrimaryKeyConstraint(dialect, ["id", "tenant"]), name="pk_t"
    )
    request = AlterTableRequest(
        table=_table(dialect),
        primary_key=ConstraintChangeShape(
            ConstraintKind.PRIMARY_KEY,
            TableObjectOperation.ALTER,
            name="pk_t",
            columns=("id", "tenant"),
            old_declaration=old,
            declaration=new,
        ),
        requested=(AlterTableProperty.PRIMARY_KEY,),
    )

    answer = dialect.suggest_alter_table(request)

    _assert_valued(answer)
    assert _sql(answer) == [
        'ALTER TABLE "t" DROP PRIMARY KEY',
        'ALTER TABLE "t" ADD CONSTRAINT "pk_t" PRIMARY KEY ("id", "tenant")',
    ]
    assert [step.role for step in answer.steps] == [
        AlterStepRole.DROP_CONSTRAINT,
        AlterStepRole.ADD_CONSTRAINT,
    ]


# ---------------------------------------------------------------------------
# Sequences, table rename and the complete chain
# ---------------------------------------------------------------------------


def test_sequence_create_and_drop_are_valued(dialect):
    request = AlterTableRequest(
        table=_table(dialect),
        sequences=(
            SequenceChangeShape(TableObjectOperation.CREATE, name="s"),
            SequenceChangeShape(TableObjectOperation.DROP, name="old_s"),
        ),
        requested=(AlterTableProperty.SEQUENCES,),
    )

    answer = dialect.suggest_alter_table(request)

    _assert_valued(answer)
    assert _sql(answer) == ['CREATE SEQUENCE "s"', 'DROP SEQUENCE "old_s"']
    assert [step.role for step in answer.steps] == [
        AlterStepRole.SEQUENCE_CREATE,
        AlterStepRole.SEQUENCE_DROP,
    ]


def test_sequence_rename_is_refused(dialect):
    request = AlterTableRequest(
        table=_table(dialect),
        sequences=(SequenceChangeShape(TableObjectOperation.RENAME, name="s", new_name="s2"),),
        requested=(AlterTableProperty.SEQUENCES,),
    )

    answer = dialect.suggest_alter_table(request)

    _assert_refused(answer, (ChangePointFallback.OTHER_CLAUSE,), "ALTER SEQUENCE")


def test_unnamed_sequence_create_is_refused(dialect):
    request = AlterTableRequest(
        table=_table(dialect),
        sequences=(SequenceChangeShape(TableObjectOperation.CREATE),),
        requested=(AlterTableProperty.SEQUENCES,),
    )

    answer = dialect.suggest_alter_table(request)

    _assert_refused(answer, (ChangePointFallback.SUPPLY_FIELD,), "sequence name")


def test_table_rename_is_valued(dialect):
    request = AlterTableRequest(
        table=_table(dialect),
        rename="t2",
        requested=(AlterTableProperty.TABLE,),
    )

    answer = dialect.suggest_alter_table(request)

    _assert_valued(answer)
    assert _sql(answer) == ['ALTER TABLE "t" RENAME TO "t2"']
    assert answer.steps[0].role is AlterStepRole.RENAME_TABLE


def test_full_chain_drops_before_adds_and_renames_last(dialect):
    old_fk = _foreign_key(dialect, ["user_id"], name="fk_user")
    unique = _unique(dialect, ["email"], name="uq_email")
    request = AlterTableRequest(
        table=_table(dialect),
        sequences=(
            SequenceChangeShape(TableObjectOperation.CREATE, name="s"),
            SequenceChangeShape(TableObjectOperation.DROP, name="old_s"),
        ),
        columns=(
            ColumnChangeShape("old", TableObjectOperation.DROP),
            ColumnChangeShape("a", TableObjectOperation.RENAME, new_name="b"),
            ColumnChangeShape(
                "amount",
                TableObjectOperation.ALTER,
                old_declaration=_column(dialect, "amount", "NUMBER(10,2)"),
                new_declaration=_column(dialect, "amount", "NUMBER(18,2)"),
            ),
            ColumnChangeShape(
                "email",
                TableObjectOperation.CREATE,
                new_declaration=_column(dialect, "email", "VARCHAR(100)"),
            ),
        ),
        constraints=(
            ConstraintChangeShape(
                ConstraintKind.FOREIGN_KEY,
                TableObjectOperation.DROP,
                name="fk_user",
                columns=("user_id",),
                references="users(id)",
                old_declaration=old_fk,
            ),
            ConstraintChangeShape(
                ConstraintKind.UNIQUE,
                TableObjectOperation.CREATE,
                name="uq_email",
                columns=("email",),
                declaration=unique,
            ),
        ),
        comments=(
            CommentChangeShape(CommentTarget.TABLE, TableObjectOperation.ALTER, new_text="hello"),
            CommentChangeShape(
                CommentTarget.COLUMN,
                TableObjectOperation.ALTER,
                column="email",
                new_text="who",
            ),
        ),
        rename="t2",
        requested=(
            AlterTableProperty.TABLE,
            AlterTableProperty.COLUMNS,
            AlterTableProperty.CONSTRAINTS,
            AlterTableProperty.COMMENTS,
            AlterTableProperty.SEQUENCES,
        ),
    )

    answer = dialect.suggest_alter_table(request)

    _assert_valued(answer)
    assert [step.role for step in answer.steps] == [
        AlterStepRole.SEQUENCE_CREATE,
        AlterStepRole.DROP_DEPENDENT_CONSTRAINT,
        AlterStepRole.DROP_COLUMN,
        AlterStepRole.RENAME_COLUMN,
        AlterStepRole.MODIFY_COLUMN,
        AlterStepRole.ADD_COLUMN,
        AlterStepRole.ADD_CONSTRAINT,
        AlterStepRole.COMMENT,
        AlterStepRole.COMMENT,
        AlterStepRole.SEQUENCE_DROP,
        AlterStepRole.RENAME_TABLE,
    ]
    assert _sql(answer) == [
        'CREATE SEQUENCE "s"',
        'ALTER TABLE "t" DROP FOREIGN KEY ("user_id")',
        'ALTER TABLE "t" DROP COLUMN "old"',
        'ALTER TABLE "t" RENAME COLUMN "a" TO "b"',
        'ALTER TABLE "t" MODIFY COLUMN "amount" NUMBER(18,2)',
        'ALTER TABLE "t" ADD COLUMN "email" VARCHAR(100)',
        'ALTER TABLE "t" ADD CONSTRAINT "uq_email" UNIQUE ("email")',
        "COMMENT ON TABLE \"t\" IS 'hello'",
        'COMMENT ON COLUMN "t"."email" IS \'who\'',
        'DROP SEQUENCE "old_s"',
        'ALTER TABLE "t" RENAME TO "t2"',
    ]
    assert answer.ordered is True
    assert answer.reports_cover(request.requested)
    assert all(report.honoured for report in answer.property_reports)
    assert answer.failure_policy is not None
    assert TableAdvisory.NON_TRANSACTIONAL_CHAIN in answer.advisories


# ---------------------------------------------------------------------------
# Refusals for object kinds Snowflake cannot spell
# ---------------------------------------------------------------------------


def test_column_reorder_is_refused_with_the_rebuild_route(dialect):
    request = AlterTableRequest(
        table=_table(dialect),
        columns=(
            ColumnChangeShape(
                "name",
                TableObjectOperation.REORDER,
                new_declaration=_column(dialect, "name", "VARCHAR(10)"),
            ),
        ),
        requested=(AlterTableProperty.COLUMNS,),
    )

    answer = dialect.suggest_alter_table(request)

    _assert_refused(answer, (ChangePointFallback.REBUILD,), "column-position clause")


def test_index_change_is_refused(dialect):
    request = AlterTableRequest(
        table=_table(dialect),
        indexes=(IndexChangeShape("ix", TableObjectOperation.DROP),),
        requested=(AlterTableProperty.INDEXES,),
    )

    answer = dialect.suggest_alter_table(request)

    _assert_refused(answer, (ChangePointFallback.MIGRATION,), "no secondary indexes")


def test_partition_change_is_refused_with_the_cluster_route(dialect):
    request = AlterTableRequest(
        table=_table(dialect),
        partition=object(),
        requested=(AlterTableProperty.PARTITION,),
    )

    answer = dialect.suggest_alter_table(request)

    _assert_refused(answer, (ChangePointFallback.OTHER_CLAUSE,), "CLUSTER BY")


def test_table_options_change_is_refused(dialect):
    request = AlterTableRequest(
        table=_table(dialect),
        table_options=TableOptionsChangeShape(old=object(), new=object(), changed=("options",)),
        requested=(AlterTableProperty.TABLE_OPTIONS,),
    )

    answer = dialect.suggest_alter_table(request)

    _assert_refused(answer, (ChangePointFallback.MIGRATION,), "table options")


def test_non_table_reference_is_refused(dialect):
    request = AlterTableRequest(
        table=None,
        columns=(ColumnChangeShape("x", TableObjectOperation.DROP),),
        requested=(AlterTableProperty.COLUMNS,),
    )

    answer = dialect.suggest_alter_table(request)

    _assert_refused(answer, (ChangePointFallback.SUPPLY_DECLARATION,), "Table reference")


def test_missing_column_declaration_is_refused(dialect):
    request = AlterTableRequest(
        table=_table(dialect),
        columns=(ColumnChangeShape("x", TableObjectOperation.CREATE),),
        requested=(AlterTableProperty.COLUMNS,),
    )

    answer = dialect.suggest_alter_table(request)

    _assert_refused(answer, (ChangePointFallback.SUPPLY_DECLARATION,), "ColumnDefinition")


def test_missing_constraint_declaration_is_refused(dialect):
    request = AlterTableRequest(
        table=_table(dialect),
        constraints=(
            ConstraintChangeShape(
                ConstraintKind.UNIQUE,
                TableObjectOperation.CREATE,
                name="uq_email",
                columns=("email",),
            ),
        ),
        requested=(AlterTableProperty.CONSTRAINTS,),
    )

    answer = dialect.suggest_alter_table(request)

    _assert_refused(answer, (ChangePointFallback.SUPPLY_DECLARATION,), "TableConstraint")
