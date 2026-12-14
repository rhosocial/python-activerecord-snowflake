# tests/rhosocial/activerecord_snowflake_test/feature/backend/snowflake/test_alter_operation_suggestion.py
"""Snowflake's per-operation ALTER suggestions: one protocol, one answer each.

Every ``AlterTableOperation`` has its own request class, protocol, method and
value class. Snowflake implements all twenty decision points: the ones its
grammar spells answer with a native statement, the primary key composes the
drop and the add, and the ones with no standard-table mechanism refuse
explicitly with a typed route and a reason.

These tests are offline: each builds one typed request from core's expression
nodes and reads the answer through ``resolve_alter_suggestion``, the same entry
point a consumer uses.
"""

import pytest
from rhosocial.activerecord.backend.expression import Column, ComparisonPredicate, Parameter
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
from rhosocial.activerecord.backend.suggestion import (
    AlterAddColumnRequest,
    AlterAddConstraintRequest,
    AlterAddIndexRequest,
    AlterAddPrimaryKeyRequest,
    AlterAlterSequenceRequest,
    AlterCommentRequest,
    AlterCreateSequenceRequest,
    AlterDropColumnRequest,
    AlterDropConstraintRequest,
    AlterDropIndexRequest,
    AlterDropPrimaryKeyRequest,
    AlterDropSequenceRequest,
    AlterModifyColumnRequest,
    AlterPartitionRequest,
    AlterRenameColumnRequest,
    AlterRenameConstraintRequest,
    AlterRenameIndexRequest,
    AlterRenameTableRequest,
    AlterReorderColumnRequest,
    AlterStepRole,
    AlterTableOperation,
    AlterTableOptionsRequest,
    ChangePointFallback,
    CommentTarget,
    SuggestionAnswerStatus,
    SuggestionValueState,
    TableObjectOperation,
    definitions,
)
from rhosocial.activerecord.backend.suggestion import protocols as suggestion_protocols
from rhosocial.activerecord.backend.suggestion import resolve_alter_suggestion

from rhosocial.activerecord.backend.impl.snowflake.dialect import SnowflakeDialect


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


def _request(dialect, operation):
    """One semantically complete request per operation."""
    table = _table(dialect)
    column = _column(dialect, "email", "VARCHAR(100)", ColumnNotNullConstraint(dialect))
    unique = _unique(dialect, ["email"], name="uq_email")
    primary_key = TableConstraint(
        dialect, branch=TablePrimaryKeyConstraint(dialect, ["id"]), name="pk_t"
    )
    builders = {
        AlterTableOperation.ADD_COLUMN: lambda: AlterAddColumnRequest(
            table=table, declaration=column
        ),
        AlterTableOperation.DROP_COLUMN: lambda: AlterDropColumnRequest(table=table, name="legacy"),
        AlterTableOperation.RENAME_COLUMN: lambda: AlterRenameColumnRequest(
            table=table, name="legacy", new_name="current"
        ),
        AlterTableOperation.MODIFY_COLUMN: lambda: AlterModifyColumnRequest(
            table=table,
            name="amount",
            old_declaration=_column(dialect, "amount", "NUMBER(10,2)"),
            new_declaration=_column(dialect, "amount", "NUMBER(18,2)"),
        ),
        AlterTableOperation.REORDER_COLUMN: lambda: AlterReorderColumnRequest(
            table=table, name="amount"
        ),
        AlterTableOperation.ADD_INDEX: lambda: AlterAddIndexRequest(table=table),
        AlterTableOperation.DROP_INDEX: lambda: AlterDropIndexRequest(
            table=table, name="ix_amount"
        ),
        AlterTableOperation.RENAME_INDEX: lambda: AlterRenameIndexRequest(
            table=table, name="ix_amount", new_name="ix_value"
        ),
        AlterTableOperation.ADD_CONSTRAINT: lambda: AlterAddConstraintRequest(
            table=table, declaration=unique
        ),
        AlterTableOperation.DROP_CONSTRAINT: lambda: AlterDropConstraintRequest(
            table=table, name="uq_email", old_declaration=unique
        ),
        AlterTableOperation.RENAME_CONSTRAINT: lambda: AlterRenameConstraintRequest(
            table=table, name="uq_email", new_name="uq_mail"
        ),
        AlterTableOperation.ADD_PRIMARY_KEY: lambda: AlterAddPrimaryKeyRequest(
            table=table, declaration=primary_key
        ),
        AlterTableOperation.DROP_PRIMARY_KEY: lambda: AlterDropPrimaryKeyRequest(
            table=table, name="pk_t", old_declaration=primary_key
        ),
        AlterTableOperation.COMMENT: lambda: AlterCommentRequest(
            table=table,
            target=CommentTarget.TABLE,
            change=TableObjectOperation.ALTER,
            new_text="hello",
        ),
        AlterTableOperation.CREATE_SEQUENCE: lambda: AlterCreateSequenceRequest(
            table=table, name="s"
        ),
        AlterTableOperation.DROP_SEQUENCE: lambda: AlterDropSequenceRequest(
            table=table, name="old_s"
        ),
        AlterTableOperation.ALTER_SEQUENCE: lambda: AlterAlterSequenceRequest(
            table=table, name="s", new_name="s2"
        ),
        AlterTableOperation.PARTITION: lambda: AlterPartitionRequest(table=table),
        AlterTableOperation.TABLE_OPTIONS: lambda: AlterTableOptionsRequest(table=table),
        AlterTableOperation.RENAME_TABLE: lambda: AlterRenameTableRequest(
            table=table, new_name="t2"
        ),
    }
    return builders[operation]()


def _protocol(operation):
    camel = "".join(part.capitalize() for part in operation.value.split("_"))
    return vars(suggestion_protocols)[f"Alter{camel}SuggestionSupport"]


def _value_class(operation):
    camel = "".join(part.capitalize() for part in operation.value.split("_"))
    return vars(definitions)[f"Alter{camel}Suggestion"]


def _sql(answer):
    return [statement.to_sql()[0] for statement in answer.statements]


# ---------------------------------------------------------------------------
# Every operation is a separate decision point
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("operation", list(AlterTableOperation), ids=lambda op: op.value)
def test_every_operation_is_a_separate_protocol(dialect, operation):
    """Snowflake implements all twenty, each through its own method."""
    protocol = _protocol(operation)
    assert isinstance(dialect, protocol)
    method = "suggest_alter_" + operation.value
    assert callable(getattr(dialect, method, None))


@pytest.mark.parametrize("operation", list(AlterTableOperation), ids=lambda op: op.value)
def test_every_answer_is_the_operation_s_own_value(dialect, operation):
    request = _request(dialect, operation)
    resolution = resolve_alter_suggestion(dialect, request)
    assert resolution.implemented is True
    assert isinstance(resolution.answer, _value_class(operation))
    assert type(request).OPERATION is operation


@pytest.mark.parametrize("operation", list(AlterTableOperation), ids=lambda op: op.value)
def test_every_answer_is_explained_and_reports_the_request(dialect, operation):
    request = _request(dialect, operation)
    answer = resolve_alter_suggestion(dialect, request).answer
    assert answer.reports_cover(request.requested)
    if answer.status is SuggestionAnswerStatus.REFUSED:
        assert answer.state is SuggestionValueState.ABSENT
        assert answer.fallbacks or answer.alternatives
        assert answer.reason
    else:
        assert answer.status is SuggestionAnswerStatus.SATISFIED
        if answer.state is SuggestionValueState.VALUED:
            assert answer.statements
            assert len(answer.statements) == len(answer.steps)
            assert all(step.statement is not None for step in answer.steps)
        else:
            assert answer.statements == ()


# ---------------------------------------------------------------------------
# Native answers
# ---------------------------------------------------------------------------


def test_add_column_is_native(dialect):
    answer = dialect.suggest_alter_add_column(
        AlterAddColumnRequest(
            table=_table(dialect),
            declaration=_column(dialect, "email", "VARCHAR(100)", ColumnNotNullConstraint(dialect)),
        )
    )
    assert _sql(answer) == ['ALTER TABLE "t" ADD COLUMN "email" VARCHAR(100) NOT NULL']
    assert answer.step_roles == (AlterStepRole.ADD_COLUMN,)
    assert answer.failure_policy is not None


def test_add_column_if_not_exists_is_native(dialect):
    answer = dialect.suggest_alter_add_column(
        AlterAddColumnRequest(
            table=_table(dialect),
            declaration=_column(dialect, "email", "VARCHAR(100)"),
            if_not_exists=True,
        )
    )
    assert _sql(answer) == ['ALTER TABLE "t" ADD COLUMN IF NOT EXISTS "email" VARCHAR(100)']


def test_add_column_if_not_exists_with_default_is_refused(dialect):
    answer = dialect.suggest_alter_add_column(
        AlterAddColumnRequest(
            table=_table(dialect),
            declaration=_column(
                dialect, "email", "VARCHAR(100)", ColumnDefaultConstraint(dialect, "x")
            ),
            if_not_exists=True,
        )
    )
    assert answer.status is SuggestionAnswerStatus.REFUSED
    assert answer.fallbacks == (ChangePointFallback.OTHER_CLAUSE,)


def test_drop_column_is_native(dialect):
    answer = dialect.suggest_alter_drop_column(
        AlterDropColumnRequest(table=_table(dialect), name="legacy")
    )
    assert _sql(answer) == ['ALTER TABLE "t" DROP COLUMN "legacy"']


def test_rename_column_is_native(dialect):
    answer = dialect.suggest_alter_rename_column(
        AlterRenameColumnRequest(table=_table(dialect), name="a", new_name="b")
    )
    assert _sql(answer) == ['ALTER TABLE "t" RENAME COLUMN "a" TO "b"']


def test_modify_column_is_native_and_keeps_the_data_flag(dialect):
    answer = dialect.suggest_alter_modify_column(
        AlterModifyColumnRequest(
            table=_table(dialect),
            name="amount",
            old_declaration=_column(dialect, "amount", "NUMBER(18,2)"),
            new_declaration=_column(dialect, "amount", "NUMBER(10,2)"),
            data_change=True,
        )
    )
    assert _sql(answer) == ['ALTER TABLE "t" MODIFY COLUMN "amount" NUMBER(10,2)']
    assert answer.requires_data is True
    assert answer.missing_data is True
    assert answer.is_complete is False


def test_modify_column_reports_each_changed_property(dialect):
    old = _column(
        dialect,
        "col",
        "NUMBER(10)",
        ColumnNotNullConstraint(dialect),
        ColumnDefaultConstraint(dialect, 1),
    )
    new = _column(
        dialect,
        "col",
        "VARCHAR(10)",
        ColumnNullableConstraint(dialect),
        ColumnDefaultConstraint(dialect, 2),
    )
    answer = dialect.suggest_alter_modify_column(
        AlterModifyColumnRequest(
            table=_table(dialect), name="col", old_declaration=old, new_declaration=new
        )
    )
    assert answer.step_roles == (AlterStepRole.MODIFY_COLUMN,)
    assert _sql(answer) == [
        'ALTER TABLE "t" MODIFY COLUMN "col" VARCHAR(10) NULL DEFAULT 2'
    ]


def test_modify_column_with_a_new_key_constraint_is_refused(dialect):
    """``MODIFY COLUMN`` carries type/nullability/default only."""
    answer = dialect.suggest_alter_modify_column(
        AlterModifyColumnRequest(
            table=_table(dialect),
            name="email",
            old_declaration=_column(dialect, "email", "VARCHAR(100)"),
            new_declaration=_column(
                dialect, "email", "VARCHAR(100)", ColumnUniqueConstraint(dialect)
            ),
        )
    )
    assert answer.status is SuggestionAnswerStatus.REFUSED
    assert answer.state is SuggestionValueState.ABSENT
    assert ChangePointFallback.MIGRATION in answer.fallbacks
    assert "MODIFY COLUMN" in answer.reason


def test_add_constraint_is_native(dialect):
    answer = dialect.suggest_alter_add_constraint(
        AlterAddConstraintRequest(
            table=_table(dialect), declaration=_unique(dialect, ["email"], name="uq_email")
        )
    )
    assert _sql(answer) == ['ALTER TABLE "t" ADD CONSTRAINT "uq_email" UNIQUE ("email")']


def test_drop_foreign_key_uses_the_dependent_role(dialect):
    answer = dialect.suggest_alter_drop_constraint(
        AlterDropConstraintRequest(
            table=_table(dialect),
            old_declaration=_foreign_key(dialect, ["user_id"], name="fk_user"),
        )
    )
    assert _sql(answer) == ['ALTER TABLE "t" DROP FOREIGN KEY ("user_id")']
    assert answer.step_roles == (AlterStepRole.DROP_DEPENDENT_CONSTRAINT,)


@pytest.mark.parametrize(
    "old_declaration, expected",
    [
        (
            lambda d: _unique(d, ["email"], name="uq_email"),
            'ALTER TABLE "t" DROP UNIQUE ("email")',
        ),
        (
            lambda d: _check(d, name="ck_age"),
            'ALTER TABLE "t" DROP CONSTRAINT "ck_age"',
        ),
    ],
    ids=["unique-by-name", "check-by-name"],
)
def test_drop_constraint_uses_the_kind_specific_form(dialect, old_declaration, expected):
    answer = dialect.suggest_alter_drop_constraint(
        AlterDropConstraintRequest(
            table=_table(dialect), old_declaration=old_declaration(dialect)
        )
    )
    assert _sql(answer) == [expected]


def test_primary_key_change_is_drop_then_add(dialect):
    old = TableConstraint(dialect, branch=TablePrimaryKeyConstraint(dialect, ["id"]), name="pk_t")
    new = TableConstraint(
        dialect, branch=TablePrimaryKeyConstraint(dialect, ["id", "tenant"]), name="pk_t"
    )
    dropped = dialect.suggest_alter_drop_primary_key(
        AlterDropPrimaryKeyRequest(table=_table(dialect), old_declaration=old)
    )
    added = dialect.suggest_alter_add_primary_key(
        AlterAddPrimaryKeyRequest(table=_table(dialect), declaration=new)
    )
    assert _sql(dropped) == ['ALTER TABLE "t" DROP PRIMARY KEY']
    assert _sql(added) == ['ALTER TABLE "t" ADD CONSTRAINT "pk_t" PRIMARY KEY ("id", "tenant")']


def test_comment_is_a_comment_on_statement(dialect):
    answer = dialect.suggest_alter_comment(
        AlterCommentRequest(
            table=_table(dialect),
            target=CommentTarget.TABLE,
            change=TableObjectOperation.ALTER,
            new_text="hello",
        )
    )
    assert _sql(answer) == ["COMMENT ON TABLE \"t\" IS 'hello'"]


def test_column_comment_is_native(dialect):
    answer = dialect.suggest_alter_comment(
        AlterCommentRequest(
            table=_table(dialect),
            target=CommentTarget.COLUMN,
            column="email",
            new_text="who",
        )
    )
    assert _sql(answer) == ['COMMENT ON COLUMN "t"."email" IS \'who\'']


def test_create_and_drop_sequence_are_native(dialect):
    created = dialect.suggest_alter_create_sequence(
        AlterCreateSequenceRequest(table=_table(dialect), name="s")
    )
    dropped = dialect.suggest_alter_drop_sequence(
        AlterDropSequenceRequest(table=_table(dialect), name="old_s")
    )
    assert _sql(created) == ['CREATE SEQUENCE "s"']
    assert _sql(dropped) == ['DROP SEQUENCE "old_s"']


def test_an_unnamed_sequence_create_is_refused(dialect):
    answer = dialect.suggest_alter_create_sequence(
        AlterCreateSequenceRequest(table=_table(dialect))
    )
    assert answer.status is SuggestionAnswerStatus.REFUSED
    assert answer.state is SuggestionValueState.ABSENT


def test_rename_table_is_native(dialect):
    answer = dialect.suggest_alter_rename_table(
        AlterRenameTableRequest(table=_table(dialect), new_name="t2")
    )
    assert _sql(answer) == ['ALTER TABLE "t" RENAME TO "t2"']


# ---------------------------------------------------------------------------
# Refusals keep the route and the reason
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "operation,build,fallback,fragment",
    [
        (
            AlterTableOperation.REORDER_COLUMN,
            lambda dialect: AlterReorderColumnRequest(table=_table(dialect), name="x"),
            ChangePointFallback.REBUILD,
            "column-position clause",
        ),
        (
            AlterTableOperation.ADD_INDEX,
            lambda dialect: AlterAddIndexRequest(table=_table(dialect)),
            ChangePointFallback.MIGRATION,
            "no secondary indexes",
        ),
        (
            AlterTableOperation.DROP_INDEX,
            lambda dialect: AlterDropIndexRequest(table=_table(dialect), name="ix"),
            ChangePointFallback.MIGRATION,
            "no secondary indexes",
        ),
        (
            AlterTableOperation.PARTITION,
            lambda dialect: AlterPartitionRequest(table=_table(dialect)),
            ChangePointFallback.OTHER_CLAUSE,
            "CLUSTER BY",
        ),
        (
            AlterTableOperation.TABLE_OPTIONS,
            lambda dialect: AlterTableOptionsRequest(table=_table(dialect)),
            ChangePointFallback.MIGRATION,
            "table options",
        ),
        (
            AlterTableOperation.ALTER_SEQUENCE,
            lambda dialect: AlterAlterSequenceRequest(table=_table(dialect), name="s"),
            ChangePointFallback.OTHER_CLAUSE,
            "ALTER SEQUENCE",
        ),
        (
            AlterTableOperation.RENAME_CONSTRAINT,
            lambda dialect: AlterRenameConstraintRequest(
                table=_table(dialect), name="uq", new_name="u2"
            ),
            ChangePointFallback.OTHER_CLAUSE,
            "RENAME CONSTRAINT",
        ),
        (
            AlterTableOperation.ADD_CONSTRAINT,
            lambda dialect: AlterAddConstraintRequest(
                table=_table(dialect), declaration=_check(dialect, name="ck_age")
            ),
            ChangePointFallback.REBUILD,
            "ENABLE NOVALIDATE",
        ),
    ],
    ids=[
        "reorder",
        "add-index",
        "drop-index",
        "partition",
        "table-options",
        "alter-sequence",
        "rename-constraint",
        "add-check",
    ],
)
def test_refusal_names_its_route_and_reason(dialect, operation, build, fallback, fragment):
    answer = resolve_alter_suggestion(dialect, build(dialect)).answer
    assert answer.status is SuggestionAnswerStatus.REFUSED
    assert answer.state is SuggestionValueState.ABSENT
    assert answer.fallbacks == (fallback,)
    assert fragment in answer.reason
    assert all(report.honoured is False for report in answer.property_reports)


def test_unnamed_check_removal_is_refused(dialect):
    answer = dialect.suggest_alter_drop_constraint(
        AlterDropConstraintRequest(table=_table(dialect), old_declaration=_check(dialect))
    )
    assert answer.status is SuggestionAnswerStatus.REFUSED
    assert set(answer.fallbacks) == {
        ChangePointFallback.REBUILD,
        ChangePointFallback.SUPPLY_FIELD,
    }


def test_non_table_reference_is_refused(dialect):
    answer = dialect.suggest_alter_drop_column(AlterDropColumnRequest(name="x"))
    assert answer.status is SuggestionAnswerStatus.REFUSED
    assert answer.fallbacks == (ChangePointFallback.SUPPLY_DECLARATION,)
    assert "Table reference" in answer.reason


def test_missing_column_declaration_is_refused(dialect):
    answer = dialect.suggest_alter_add_column(AlterAddColumnRequest(table=_table(dialect)))
    assert answer.status is SuggestionAnswerStatus.REFUSED
    assert "ColumnDefinition" in answer.reason


def test_missing_constraint_declaration_is_refused(dialect):
    answer = dialect.suggest_alter_add_constraint(AlterAddConstraintRequest(table=_table(dialect)))
    assert answer.status is SuggestionAnswerStatus.REFUSED
    assert "TableConstraint" in answer.reason
