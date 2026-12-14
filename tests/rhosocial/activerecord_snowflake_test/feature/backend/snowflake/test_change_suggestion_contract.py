# tests/rhosocial/activerecord_snowflake_test/feature/backend/snowflake/test_change_suggestion_contract.py
"""Snowflake's migration change-point suggestions, through the typed requests.

Each family has one request, one protocol, one method and one answer. A request
that states no change is answered ``satisfied/absent``; a real change Snowflake
cannot address is refused with the remaining route named. Snowflake can
express no column-position action and no ordinary-table index action, and its
partitioning is engine-managed.

The table-constraint point is different: the live ``TableConstraint`` nodes in
the request make Snowflake's own ``DROP PRIMARY KEY | UNIQUE | FOREIGN KEY
(cols)`` grammar reachable, so removals and redefinitions of the key kinds
produce real single-action ``AlterTableStatement`` chains. The remaining
refusals are grammar/capability gaps: an unnamed CHECK has no drop address, a
CHECK cannot be added by ``ALTER TABLE`` without ``ENABLE NOVALIDATE``, and the
enforcement/deferral/validation traits are declined by this dialect's probes.
"""

import inspect
import sys

import pytest

from rhosocial.activerecord.backend.expression import (
    Column,
    ComparisonPredicate,
    IndexDefinition,
    Parameter,
    TableCheckConstraint,
    TableConstraint,
    TableForeignKeyConstraint,
    TablePrimaryKeyConstraint,
    TableUniqueConstraint,
)
from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.expression.statements.ddl_alter import (
    AddTableConstraintAction,
    AlterTableStatement,
    DropTableConstraintAction,
)
from rhosocial.activerecord.backend.expression.statements.ddl_partition import (
    PartitionClause,
)
from rhosocial.activerecord.backend.impl.snowflake.dialect import SnowflakeDialect
from rhosocial.activerecord.backend.impl.snowflake.mixins import (
    SnowflakeColumnReorderSuggestionMixin,
    SnowflakePartitionSchemeChangeSuggestionMixin,
    SnowflakeTableConstraintChangeSuggestionMixin,
    SnowflakeTableIndexChangeSuggestionMixin,
)
from rhosocial.activerecord.backend.suggestion import (
    ChangePointFallback,
    ColumnReorderRequest,
    ColumnReorderSuggestion,
    PartitionSchemeChangeRequest,
    PartitionSchemeChangeSuggestion,
    SuggestionAnswerStatus,
    SuggestionValueState,
    TableConstraintChangeRequest,
    TableConstraintChangeSuggestion,
    TableIndexChangeRequest,
    TableIndexChangeSuggestion,
    resolve_change_point,
)
from rhosocial.activerecord.backend.suggestion.protocols import (
    ColumnReorderSuggestionSupport,
    PartitionSchemeChangeSuggestionSupport,
    TableConstraintChangeSuggestionSupport,
    TableIndexChangeSuggestionSupport,
)

CASES = [
    (
        "column_reorder",
        ColumnReorderRequest,
        ColumnReorderSuggestion,
        ColumnReorderSuggestionSupport,
        SnowflakeColumnReorderSuggestionMixin,
    ),
    (
        "table_index_change",
        TableIndexChangeRequest,
        TableIndexChangeSuggestion,
        TableIndexChangeSuggestionSupport,
        SnowflakeTableIndexChangeSuggestionMixin,
    ),
    (
        "partition_scheme_change",
        PartitionSchemeChangeRequest,
        PartitionSchemeChangeSuggestion,
        PartitionSchemeChangeSuggestionSupport,
        SnowflakePartitionSchemeChangeSuggestionMixin,
    ),
]
IDS = [case[0] for case in CASES]

#: One real, unaddressable change per family, keyed like ``CASES``.
CHANGED_REQUESTS = {
    "column_reorder": ColumnReorderRequest(
        table_name="db.public.t",
        old_order=("id", "name"),
        new_order=("name", "id"),
        reordered_columns=("name",),
    ),
    "table_index_change": TableIndexChangeRequest(
        table_name="db.public.t",
        old_indexes=(("params", {"name": "ix_name", "columns": ("name",)}),),
    ),
    "partition_scheme_change": PartitionSchemeChangeRequest(
        table_name="db.public.t",
        new_partition=("params", {"columns": ("created_at",)}),
    ),
}

CONSTRAINT_CASE = (
    "table_constraint_change",
    TableConstraintChangeRequest,
    TableConstraintChangeSuggestion,
    TableConstraintChangeSuggestionSupport,
    SnowflakeTableConstraintChangeSuggestionMixin,
)


@pytest.fixture
def dialect():
    return SnowflakeDialect(version=(8, 0, 0))


def _module_doc(mixin):
    return inspect.getdoc(sys.modules[mixin.__module__]) or ""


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


def _primary_key(dialect, columns, name=None):
    return TableConstraint(
        dialect, branch=TablePrimaryKeyConstraint(dialect, columns), name=name
    )


def _unique(dialect, columns, name=None):
    return TableConstraint(
        dialect, branch=TableUniqueConstraint(dialect, columns), name=name
    )


def _foreign_key(dialect, columns, name=None):
    return TableConstraint(
        dialect,
        branch=TableForeignKeyConstraint(
            dialect, columns, (Table(dialect, "parent"), ["id"])
        ),
        name=name,
    )


def _constraint_answer(dialect, old=(), new=(), table="t"):
    request = TableConstraintChangeRequest(
        table_name=table,
        old_constraint_declarations=tuple(old),
        new_constraint_declarations=tuple(new),
    )
    return dialect.suggest_table_constraint_change(request)


def _sql(answer):
    return [statement.to_sql()[0] for statement in answer.operations]


def _assert_refusal(answer, request, fallback_members):
    """A refusal is absent, names its routes and reports what it read."""
    assert answer.status is SuggestionAnswerStatus.REFUSED
    assert answer.state is SuggestionValueState.ABSENT
    assert answer.operations == ()
    assert answer.alternatives == fallback_members
    assert answer.reason
    assert answer.reports_cover(request.requested)
    assert all(
        isinstance(alternative, ChangePointFallback)
        for alternative in answer.alternatives
    )


# ---------------------------------------------------------------------------
# One protocol, one method, one answer per family
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "label,request_class,value_class,protocol,mixin",
    CASES,
    ids=IDS,
)
def test_protocol_is_registered(dialect, label, request_class, value_class, protocol, mixin):
    assert isinstance(dialect, protocol)


def test_constraint_protocol_is_registered(dialect):
    assert isinstance(dialect, TableConstraintChangeSuggestionSupport)


@pytest.mark.parametrize(
    "label,request_class,value_class,protocol,mixin",
    CASES,
    ids=IDS,
)
def test_method_is_owned_by_the_backend_mixin(
    dialect, label, request_class, value_class, protocol, mixin
):
    """A protocol stub returning None must never shadow the real answer."""
    method = next(
        item
        for item in vars(protocol)
        if item.startswith("suggest_") and not item.startswith("_")
    )
    declaring = next(cls for cls in type(dialect).__mro__ if method in cls.__dict__)
    assert declaring is mixin, f"{method} is resolved on {declaring!r}"


def test_constraint_method_is_owned_by_the_backend_mixin(dialect):
    method = "suggest_table_constraint_change"
    declaring = next(cls for cls in type(dialect).__mro__ if method in cls.__dict__)
    assert declaring is SnowflakeTableConstraintChangeSuggestionMixin


# ---------------------------------------------------------------------------
# No change is absent; a real change is refused with its route
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "label,request_class,value_class,protocol,mixin",
    CASES,
    ids=IDS,
)
def test_an_empty_request_is_a_satisfied_absent_answer(
    dialect, label, request_class, value_class, protocol, mixin
):
    request = request_class(table_name="db.public.t")
    resolution = resolve_change_point(dialect, request)
    assert resolution.implemented is True
    answer = resolution.answer
    assert isinstance(answer, value_class)
    assert answer.status is SuggestionAnswerStatus.SATISFIED
    assert answer.state is SuggestionValueState.ABSENT
    assert answer.operations == ()
    assert answer.reports_cover(request.requested)


@pytest.mark.parametrize(
    "label,request_class,value_class,protocol,mixin",
    CASES,
    ids=IDS,
)
def test_an_unaddressable_change_is_refused_with_the_remaining_route(
    dialect, label, request_class, value_class, protocol, mixin
):
    request = CHANGED_REQUESTS[label]
    answer = resolve_change_point(dialect, request).answer
    assert isinstance(answer, value_class)
    expected = {
        "column_reorder": (ChangePointFallback.REBUILD,),
        "table_index_change": (ChangePointFallback.REBUILD,),
        "partition_scheme_change": (ChangePointFallback.OTHER_CLAUSE,),
    }[label]
    _assert_refusal(answer, request, expected)


def test_a_no_change_request_is_not_refused(dialect):
    """The old implementation refused even an unchanged scheme; it must not."""
    request = PartitionSchemeChangeRequest(table_name="t", old_partition=None, new_partition=None)
    answer = resolve_change_point(dialect, request).answer
    assert answer.status is SuggestionAnswerStatus.SATISFIED
    assert answer.state is SuggestionValueState.ABSENT


def test_column_reorder_refusal_names_the_rebuild_route(dialect):
    request = ColumnReorderRequest(table_name="t", old_order=("a", "b"), new_order=("b", "a"))
    answer = dialect.suggest_column_reorder(request)
    assert answer.alternatives == (ChangePointFallback.REBUILD,)
    assert "rebuild the table with the new column order" in answer.reason


def test_index_change_refusal_names_the_rebuild_route(dialect):
    request = TableIndexChangeRequest(
        table_name="t", old_index_declarations=(IndexDefinition(dialect, "ix", ["a"]),)
    )
    answer = dialect.suggest_table_index_change(request)
    assert answer.alternatives == (ChangePointFallback.REBUILD,)
    assert "recreate the table as a hybrid table" in answer.reason


def test_partition_scheme_change_refusal_names_the_other_clause_route(dialect):
    """CLUSTER BY is the engine's different clause for the same intent."""
    request = PartitionSchemeChangeRequest(
        table_name="t",
        new_partition_declaration=PartitionClause(dialect, "HASH", [Column(dialect, "id")]),
    )
    answer = dialect.suggest_partition_scheme_change(request)
    assert answer.alternatives == (ChangePointFallback.OTHER_CLAUSE,)
    assert "use CLUSTER BY to co-locate rows by these columns" in answer.reason


def test_the_answer_does_not_carry_the_request_facts(dialect):
    """The request and the answer are separate values."""
    request = ColumnReorderRequest(table_name="t", old_order=("a", "b"), new_order=("b", "a"))
    answer = dialect.suggest_column_reorder(request)
    assert request is not answer
    for name in ("table_name", "old_order", "new_order", "reordered_columns"):
        assert name not in vars(answer)


# ---------------------------------------------------------------------------
# The supported half: real constraint chains from the live declarations
# ---------------------------------------------------------------------------


def test_unnamed_primary_key_removal_is_a_real_drop_by_kind(dialect):
    primary_key = _primary_key(dialect, ["id"])
    answer = _constraint_answer(dialect, old=(primary_key,))

    assert answer.state is SuggestionValueState.VALUED
    assert _sql(answer) == ['ALTER TABLE "t" DROP PRIMARY KEY']
    statement = answer.operations[0]
    assert isinstance(statement, AlterTableStatement)
    action = statement.action
    assert isinstance(action, DropTableConstraintAction)
    assert action.constraint is primary_key
    assert action.constraint_name is None


def test_unnamed_unique_removal_renders_its_columns(dialect):
    unique = _unique(dialect, ["a", "b"])
    answer = _constraint_answer(dialect, old=(unique,))

    assert _sql(answer) == ['ALTER TABLE "t" DROP UNIQUE ("a", "b")']
    assert answer.operations[0].action.constraint is unique


def test_unnamed_foreign_key_removal_renders_its_local_columns(dialect):
    foreign_key = _foreign_key(dialect, ["a"])
    answer = _constraint_answer(dialect, old=(foreign_key,))

    assert _sql(answer) == ['ALTER TABLE "t" DROP FOREIGN KEY ("a")']
    assert answer.operations[0].action.constraint is foreign_key


def test_named_check_removal_uses_the_name_form(dialect):
    check = _check(dialect, name="ck_age")
    answer = _constraint_answer(dialect, old=(check,))

    assert _sql(answer) == ['ALTER TABLE "t" DROP CONSTRAINT "ck_age"']
    action = answer.operations[0].action
    assert action.constraint_name == "ck_age"
    assert action.constraint is None


def test_unnamed_check_removal_is_refused_because_check_needs_a_name(dialect):
    request = TableConstraintChangeRequest(
        table_name="t", old_constraint_declarations=(_check(dialect),)
    )
    answer = dialect.suggest_table_constraint_change(request)
    _assert_refusal(
        answer,
        request,
        (ChangePointFallback.REBUILD, ChangePointFallback.SUPPLY_FIELD),
    )


def test_adding_a_check_is_refused_for_the_missing_enable_novalidate(dialect):
    request = TableConstraintChangeRequest(
        table_name="t", new_constraint_declarations=(_check(dialect, name="ck_age"),)
    )
    answer = dialect.suggest_table_constraint_change(request)
    _assert_refusal(answer, request, (ChangePointFallback.REBUILD,))


def test_same_name_primary_key_redefinition_drops_then_adds(dialect):
    old = _primary_key(dialect, ["a"], name="pk_t")
    new = _primary_key(dialect, ["a", "b"], name="pk_t")
    answer = _constraint_answer(dialect, old=(old,), new=(new,))

    assert answer.state is SuggestionValueState.VALUED
    assert _sql(answer) == [
        'ALTER TABLE "t" DROP PRIMARY KEY',
        'ALTER TABLE "t" ADD CONSTRAINT "pk_t" PRIMARY KEY ("a", "b")',
    ]
    drop_action, add_action = (
        answer.operations[0].action,
        answer.operations[1].action,
    )
    assert isinstance(drop_action, DropTableConstraintAction)
    assert drop_action.constraint is old
    assert isinstance(add_action, AddTableConstraintAction)
    assert add_action.constraint is new


def test_adding_a_key_is_a_real_add_statement(dialect):
    unique = _unique(dialect, ["email"], name="uq_email")
    answer = _constraint_answer(dialect, new=(unique,))

    assert _sql(answer) == [
        'ALTER TABLE "t" ADD CONSTRAINT "uq_email" UNIQUE ("email")'
    ]
    assert answer.operations[0].action.constraint is unique


def test_unchanged_declarations_need_no_action(dialect):
    unique = _unique(dialect, ["a"])
    answer = _constraint_answer(dialect, old=(unique,), new=(_unique(dialect, ["a"]),))

    assert answer.operations == ()
    assert answer.state is SuggestionValueState.ABSENT


def test_frozen_projections_without_declarations_are_refused(dialect):
    request = TableConstraintChangeRequest(
        table_name="t",
        old_constraints=(("params", {"name": "uq_name", "kind": "UNIQUE"}),),
    )
    answer = dialect.suggest_table_constraint_change(request)
    _assert_refusal(answer, request, (ChangePointFallback.SUPPLY_DECLARATION,))


def test_enriched_declarations_yield_a_complete_constraint_chain(dialect):
    """The old capability objection is gone: the live branches build the chain."""
    check = ComparisonPredicate(dialect, "=", Column(dialect, "age"), Parameter(dialect, 0))
    old = (
        TableConstraint(dialect, branch=TablePrimaryKeyConstraint(dialect, ["id"]), name="pk_t"),
        TableConstraint(dialect, branch=TableCheckConstraint(dialect, check), name="ck_age"),
    )
    new = (
        TableConstraint(dialect, branch=TableUniqueConstraint(dialect, ["email"]), name="uq_email"),
    )
    request = TableConstraintChangeRequest(
        table_name="db.public.t",
        old_constraint_declarations=old,
        new_constraint_declarations=new,
    )

    answer = dialect.suggest_table_constraint_change(request)
    assert answer.state is SuggestionValueState.VALUED
    assert [statement.to_sql()[0] for statement in answer.operations] == [
        'ALTER TABLE "db.public.t" DROP PRIMARY KEY',
        'ALTER TABLE "db.public.t" DROP CONSTRAINT "ck_age"',
        'ALTER TABLE "db.public.t" ADD CONSTRAINT "uq_email" UNIQUE ("email")',
    ]


def test_enriched_fields_belong_to_the_request_not_the_answer(dialect):
    """The declarations are input context; the answer carries only the chain."""
    partition = PartitionClause(dialect, "HASH", [Column(dialect, "name")])
    request = PartitionSchemeChangeRequest(
        table_name="db.public.t",
        old_partition_declaration=None,
        new_partition_declaration=partition,
    )
    answer = dialect.suggest_partition_scheme_change(request)
    assert answer.status is SuggestionAnswerStatus.REFUSED
    assert not any(
        name in vars(answer)
        for name in ("old_partition_declaration", "new_partition_declaration")
    )


# ---------------------------------------------------------------------------
# Evidence: the capability answers behind each refusal
# ---------------------------------------------------------------------------


def test_constraint_change_evidence(dialect):
    """ADD and the by-kind DROP are renderable; the remaining gaps are grammar."""
    assert dialect.supports_add_constraint() is True
    assert dialect.supports_drop_constraint() is True
    assert dialect.supports_drop_constraint_if_exists() is False
    assert dialect.supports_add_constraint_if_not_exists() is False
    assert dialect.supports_drop_constraint_by_kind() is True

    params = inspect.signature(DropTableConstraintAction.__init__).parameters
    assert "constraint_name" in params
    assert "constraint" in params
    assert "if_exists" in params
    assert "cascade" in params

    by_kind_doc = inspect.getdoc(dialect.supports_drop_constraint_by_kind)
    assert "CHECK" in by_kind_doc and "constraint_name is required" in by_kind_doc

    doc = _module_doc(SnowflakeTableConstraintChangeSuggestionMixin)
    assert "sql/alter-table" in doc
    assert "create-table-constraint" in doc
    assert "IF EXISTS" in doc
    assert "old_constraint_declarations" in doc
    assert "new_constraint_declarations" in doc
    assert "DropTableConstraintAction" in doc
    assert "ENABLE NOVALIDATE" in doc
    assert "projection" not in doc.lower()


def test_index_change_evidence(dialect):
    """Every plain-index probe is False and the hybrid family is unmodelled."""
    for probe in (
        "supports_create_index",
        "supports_drop_index",
        "supports_indexes",
        "supports_inline_index",
        "supports_alter_table_index_actions",
        "supports_index_if_exists",
        "supports_index_if_not_exists",
    ):
        assert getattr(dialect, probe)() is False, probe
    assert not hasattr(dialect, "format_create_hybrid_index_statement")
    assert not hasattr(dialect, "format_drop_hybrid_index_statement")
    doc = _module_doc(SnowflakeTableIndexChangeSuggestionMixin)
    assert "sql/create-index" in doc
    assert "sql/drop-index" in doc
    assert "hybrid" in doc.lower()


def test_automatic_partitioning_does_not_fabricate_a_chain(dialect):
    """AUTOMATIC capability and CLUSTER BY are not partition DDL."""
    request = PartitionSchemeChangeRequest(
        table_name="t", new_partition=("params", {"columns": ("created_at",)})
    )
    answer = dialect.suggest_partition_scheme_change(request)
    assert dialect.supports_automatic_partitioning() is True
    assert dialect.supports_table_partitioning() is False
    assert dialect.supports_cluster_by() is True
    # Clustering exists, yet it must not become a partition action chain.
    assert answer.operations == ()
    doc = _module_doc(SnowflakePartitionSchemeChangeSuggestionMixin)
    assert "micro-partitions" in doc
    assert "CLUSTER BY" in doc
    assert "tables-clustering-micropartitions" in doc
