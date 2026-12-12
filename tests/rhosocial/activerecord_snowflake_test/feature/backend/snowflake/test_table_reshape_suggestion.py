# tests/rhosocial/activerecord_snowflake_test/feature/backend/snowflake/test_table_reshape_suggestion.py
"""Snowflake's reshape, swap and data-copy suggestions.

These tests are offline: each builds the core request from expression nodes
and reads the answer the dialect returns.  A satisfying answer must be
``SATISFIED / VALUED`` and every reported step must carry its expression; a
refusal must be ``REFUSED / ABSENT``, name a ``ChangePointFallback`` and
explain itself.  No answer may be ``ABSORBED``.
"""

from types import SimpleNamespace

import pytest

from rhosocial.activerecord.backend.expression import (
    Column,
    ComparisonPredicate,
    Parameter,
)
from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.expression.statements import (
    ColumnConstraint,
    ColumnDefinition,
    ColumnPrimaryKeyConstraint,
    CreateTableStatement,
)
from rhosocial.activerecord.backend.expression.types import DataType
from rhosocial.activerecord.backend.impl.snowflake.dialect import SnowflakeDialect
from rhosocial.activerecord.backend.suggestion import (
    ChangePointFallback,
    DataCopyRequest,
    DataCopyRoute,
    DataCopySuggestionSupport,
    DependentsPolicy,
    IdentityPolicy,
    ReshapeMode,
    ReshapeProperty,
    ReshapeRoute,
    ReshapeStrategy,
    SuggestionAnswerStatus,
    SuggestionValueState,
    SwapStrategy,
    TableReshapeRequest,
    TableReshapeSuggestionSupport,
    TableSwapRequest,
    TableSwapSuggestionSupport,
)

_DIALECT = SnowflakeDialect(version=(8, 0, 0))


@pytest.fixture
def dialect():
    return _DIALECT


def _table(name):
    return Table(_DIALECT, name)


def _declaration(name, columns):
    return CreateTableStatement(
        _DIALECT,
        Table(_DIALECT, name),
        [
            ColumnDefinition(
                _DIALECT,
                column_name,
                DataType.as_type(_DIALECT, sql_type),
                constraints=(
                    [ColumnConstraint(_DIALECT, branch=ColumnPrimaryKeyConstraint(_DIALECT))]
                    if primary
                    else []
                ),
            )
            for column_name, sql_type, primary in columns
        ],
    )


def _rule(value):
    return ComparisonPredicate(
        _DIALECT,
        "=",
        Column(_DIALECT, "bucket"),
        Parameter(_DIALECT, value, inline=True),
    )


def _sql(statements):
    return [statement.to_sql()[0] for statement in statements]


def _assert_reshape_valued(answer):
    assert answer.status is SuggestionAnswerStatus.SATISFIED
    assert answer.state is SuggestionValueState.VALUED
    assert answer.is_actionable
    assert len(answer.statements) == len(answer.steps)
    assert all(step.statement is not None for step in answer.steps)


def _assert_reshape_refused(answer, alternatives, reason_fragment, requested=()):
    assert answer.status is SuggestionAnswerStatus.REFUSED
    assert answer.state is SuggestionValueState.ABSENT
    assert answer.native is None
    assert answer.swaps == ()
    assert answer.copies == ()
    assert answer.steps == ()
    assert answer.statements == ()
    assert answer.alternatives == alternatives
    assert reason_fragment in answer.reason
    if requested:
        assert answer.reports_cover(requested)


def _assert_swap_valued(answer):
    assert answer.status is SuggestionAnswerStatus.SATISFIED
    assert answer.state is SuggestionValueState.VALUED
    assert answer.is_actionable
    assert answer.atomic is True
    assert answer.window == "0"
    assert len(answer.statements) == len(answer.steps)
    assert all(step.statement is not None for step in answer.steps)


def _assert_swap_refused(answer, alternatives, reason_fragment):
    assert answer.status is SuggestionAnswerStatus.REFUSED
    assert answer.state is SuggestionValueState.ABSENT
    assert answer.statements == ()
    assert answer.steps == ()
    assert answer.rollback_statements == ()
    assert answer.alternatives == alternatives
    assert reason_fragment in answer.reason


def test_dialect_implements_the_three_reshape_protocols(dialect):
    assert isinstance(dialect, TableReshapeSuggestionSupport)
    assert isinstance(dialect, TableSwapSuggestionSupport)
    assert isinstance(dialect, DataCopySuggestionSupport)


# ---------------------------------------------------------------------------
# Swap: replace (SWAP WITH) and new name (RENAME TO)
# ---------------------------------------------------------------------------


def test_replace_swap_uses_swap_with_and_reports_a_zero_window(dialect):
    answer = dialect.suggest_table_swap(
        TableSwapRequest(
            staging_name="orders__stg",
            table=_table("orders"),
            backup_name="orders__bak",
        )
    )

    _assert_swap_valued(answer)
    assert answer.strategy is SwapStrategy.SWAP_WITH
    assert _sql(answer.statements) == ['ALTER TABLE "orders" SWAP WITH "orders__stg"']
    assert answer.steps[0].role.value == "swap_after"
    assert answer.rollback_statements


def test_new_name_swap_renames_staging_to_the_final_name(dialect):
    answer = dialect.suggest_table_swap(
        TableSwapRequest(
            staging_name="orders_2026_01__stg",
            final_name="orders_2026_01",
        )
    )

    _assert_swap_valued(answer)
    assert answer.strategy is SwapStrategy.NATIVE
    assert _sql(answer.statements) == [
        'ALTER TABLE "orders_2026_01__stg" RENAME TO "orders_2026_01"'
    ]
    assert _sql(answer.rollback_statements) == [
        'ALTER TABLE "orders_2026_01" RENAME TO "orders_2026_01__stg"'
    ]


def test_replace_swap_refuses_a_non_table_old_reference(dialect):
    answer = dialect.suggest_table_swap(
        TableSwapRequest(
            staging_name="orders__stg",
            table=SimpleNamespace(name="orders"),
            backup_name="orders__bak",
        )
    )

    _assert_swap_refused(answer, (ChangePointFallback.SUPPLY_DECLARATION,), "Table reference")


def test_replace_swap_refuses_a_different_final_name(dialect):
    answer = dialect.suggest_table_swap(
        TableSwapRequest(
            staging_name="orders__stg",
            table=_table("orders"),
            final_name="orders_2026",
            backup_name="orders__bak",
        )
    )

    _assert_swap_refused(answer, (ChangePointFallback.SUPPLY_FIELD,), "new-name form")


def test_new_name_swap_refuses_the_same_staging_and_final_name(dialect):
    answer = dialect.suggest_table_swap(
        TableSwapRequest(staging_name="orders_2026", final_name="orders_2026")
    )

    _assert_swap_refused(answer, (ChangePointFallback.SUPPLY_FIELD,), "differ")


# ---------------------------------------------------------------------------
# Data copy: INSERT ... SELECT with a chunk key
# ---------------------------------------------------------------------------


def test_insert_select_copy_reports_chunk_key_and_batch(dialect):
    answer = dialect.suggest_data_copy(
        DataCopyRequest(
            source=_table("orders"),
            target=_table("orders__stg"),
            columns=(("id", "id"), ("amount", "amount")),
            chunk_key=("id",),
            batch_size=1000,
            preserve_identity=True,
        )
    )

    assert answer.status is SuggestionAnswerStatus.SATISFIED
    assert answer.state is SuggestionValueState.VALUED
    assert answer.route is DataCopyRoute.INSERT_SELECT
    assert answer.chunk_key == ("id",)
    assert answer.batch_limit == 1000
    assert answer.identity_policy is IdentityPolicy.PRESERVE
    assert answer.copy_statements == ()
    assert answer.is_actionable
    assert _sql(answer.validation) == [
        'SELECT COUNT(*) FROM "orders"',
        'SELECT COUNT(*) FROM "orders__stg"',
    ]


def test_copy_without_a_chunk_key_is_refused(dialect):
    answer = dialect.suggest_data_copy(
        DataCopyRequest(source=_table("orders"), target=_table("orders__stg"))
    )

    assert answer.status is SuggestionAnswerStatus.REFUSED
    assert answer.state is SuggestionValueState.ABSENT
    assert answer.route is DataCopyRoute.UNSUPPORTED
    assert answer.alternatives == (ChangePointFallback.SUPPLY_FIELD,)
    assert "chunk key" in answer.reason
    assert not answer.is_actionable


def test_online_copy_is_refused(dialect):
    answer = dialect.suggest_data_copy(
        DataCopyRequest(
            source=_table("orders"),
            target=_table("orders__stg"),
            chunk_key=("id",),
            online=True,
        )
    )

    assert answer.status is SuggestionAnswerStatus.REFUSED
    assert answer.alternatives == (
        ChangePointFallback.MIGRATION,
        ChangePointFallback.AUTHORISED_PLAN,
    )
    assert "online" in answer.reason


def test_partitioned_copy_is_refused(dialect):
    answer = dialect.suggest_data_copy(
        DataCopyRequest(
            source=_table("orders"),
            target=_table("orders__stg"),
            chunk_key=("id",),
            target_partition=object(),
        )
    )

    assert answer.status is SuggestionAnswerStatus.REFUSED
    assert answer.alternatives == (ChangePointFallback.OTHER_CLAUSE,)
    assert "CLUSTER BY" in answer.reason


def test_opaque_source_filter_is_refused(dialect):
    answer = dialect.suggest_data_copy(
        DataCopyRequest(
            source=_table("orders"),
            target=_table("orders__stg"),
            chunk_key=("id",),
            source_filter=object(),
        )
    )

    assert answer.status is SuggestionAnswerStatus.REFUSED
    assert answer.alternatives == (ChangePointFallback.SUPPLY_DECLARATION,)
    assert "expression" in answer.reason


# ---------------------------------------------------------------------------
# One-to-one reshape through a shadow
# ---------------------------------------------------------------------------


def test_shadow_reshape_creates_staging_copies_and_swaps(dialect):
    declaration = _declaration(
        "orders",
        [("id", "BIGINT", True), ("amount", "NUMBER(18,2)", False)],
    )
    request = TableReshapeRequest(
        ReshapeMode.RESHAPE,
        (_table("orders"),),
        (_table("orders"),),
        target_declarations=(declaration,),
        staging_names=("orders__stg",),
        backup_names=("orders__bak",),
        column_mappings=((("id", "id"), ("amount", "amount")),),
        requested=(
            ReshapeProperty.ROUTE,
            ReshapeProperty.SWAP,
            ReshapeProperty.COPY,
            ReshapeProperty.VALIDATION,
            ReshapeProperty.IDENTITY,
        ),
    )

    answer = dialect.suggest_table_reshape(request)

    _assert_reshape_valued(answer)
    assert answer.mode is ReshapeMode.RESHAPE
    assert answer.route is ReshapeRoute.SHADOW
    assert answer.dependents_policy is DependentsPolicy.UNKNOWN
    assert answer.window == "0"
    assert answer.requires_data is True
    assert answer.requires_quiesce is True
    assert len(answer.swaps) == 1
    assert len(answer.copies) == 1
    assert answer.swaps[0].strategy is SwapStrategy.SWAP_WITH
    assert answer.swaps[0].atomic is True
    assert answer.swaps[0].window == "0"
    assert answer.copies[0].route is DataCopyRoute.INSERT_SELECT
    assert answer.copies[0].chunk_key == ("id",)
    assert answer.reports_cover(request.requested)
    assert all(report.honoured for report in answer.property_reports)
    assert _sql(answer.statements) == [
        'CREATE TABLE "orders__stg" ("id" BIGINT PRIMARY KEY, "amount" NUMBER(18,2))',
        'INSERT INTO "orders__stg" ("id", "amount") SELECT "id", "amount" FROM "orders"',
        'ALTER TABLE "orders__stg" RENAME TO "orders__bak"',
    ]
    assert _sql(answer.swaps[0].statements) == ['ALTER TABLE "orders" SWAP WITH "orders__stg"']


def test_reshape_to_a_new_name_renames_staging_and_backs_up_source(dialect):
    declaration = _declaration("orders_2026", [("id", "BIGINT", True)])
    request = TableReshapeRequest(
        ReshapeMode.RESHAPE,
        (_table("orders"),),
        (_table("orders_2026"),),
        target_declarations=(declaration,),
        staging_names=("orders_2026__stg",),
        backup_names=("orders__bak",),
        column_mappings=((("id", "id"),),),
        requested=(ReshapeProperty.ROUTE, ReshapeProperty.SWAP, ReshapeProperty.COPY),
    )

    answer = dialect.suggest_table_reshape(request)

    _assert_reshape_valued(answer)
    assert answer.swaps[0].strategy is SwapStrategy.NATIVE
    assert _sql(answer.swaps[0].statements) == [
        'ALTER TABLE "orders_2026__stg" RENAME TO "orders_2026"'
    ]
    assert _sql(answer.statements) == [
        'CREATE TABLE "orders_2026__stg" ("id" BIGINT PRIMARY KEY)',
        'INSERT INTO "orders_2026__stg" ("id") SELECT "id" FROM "orders"',
        'ALTER TABLE "orders" RENAME TO "orders__bak"',
    ]


def test_shadow_reshape_without_a_declaration_carries_the_source_structure(dialect):
    request = TableReshapeRequest(
        ReshapeMode.RESHAPE,
        (_table("orders"),),
        (_table("orders"),),
        staging_names=("orders__stg",),
        backup_names=("orders__bak",),
        column_mappings=((("id", "id"),),),
        requested=(ReshapeProperty.ROUTE, ReshapeProperty.SWAP, ReshapeProperty.COPY),
    )

    answer = dialect.suggest_table_reshape(request)

    _assert_reshape_valued(answer)
    assert _sql(answer.statements)[0] == 'CREATE TABLE "orders__stg" LIKE "orders"'
    assert answer.copies[0].chunk_key == ("id",)


def test_native_reshape_is_refused_with_the_rebuild_route(dialect):
    request = TableReshapeRequest(
        ReshapeMode.RESHAPE,
        (_table("orders"),),
        (_table("orders"),),
        strategy=ReshapeStrategy.NATIVE,
        staging_names=("orders__stg",),
        backup_names=("orders__bak",),
        column_mappings=((("id", "id"),),),
        requested=(ReshapeProperty.ROUTE, ReshapeProperty.NATIVE),
    )

    answer = dialect.suggest_table_reshape(request)

    _assert_reshape_refused(
        answer,
        (ChangePointFallback.REBUILD, ChangePointFallback.MIGRATION),
        "NATIVE",
        request.requested,
    )


def test_online_reshape_is_refused(dialect):
    request = TableReshapeRequest(
        ReshapeMode.RESHAPE,
        (_table("orders"),),
        (_table("orders"),),
        online=True,
        staging_names=("orders__stg",),
        backup_names=("orders__bak",),
        column_mappings=((("id", "id"),),),
        requested=(ReshapeProperty.ROUTE,),
    )

    answer = dialect.suggest_table_reshape(request)

    _assert_reshape_refused(
        answer,
        (ChangePointFallback.MIGRATION, ChangePointFallback.AUTHORISED_PLAN),
        "online",
        request.requested,
    )


def test_partitioned_reshape_is_refused_with_the_cluster_route(dialect):
    request = TableReshapeRequest(
        ReshapeMode.RESHAPE,
        (_table("orders"),),
        (_table("orders"),),
        target_partition=object(),
        staging_names=("orders__stg",),
        backup_names=("orders__bak",),
        column_mappings=((("id", "id"),),),
        requested=(ReshapeProperty.ROUTE,),
    )

    answer = dialect.suggest_table_reshape(request)

    _assert_reshape_refused(
        answer, (ChangePointFallback.OTHER_CLAUSE,), "CLUSTER BY", request.requested
    )


def test_reshape_without_a_staging_name_is_refused(dialect):
    request = TableReshapeRequest(
        ReshapeMode.RESHAPE,
        (_table("orders"),),
        (_table("orders"),),
        backup_names=("orders__bak",),
        column_mappings=((("id", "id"),),),
        requested=(ReshapeProperty.ROUTE,),
    )

    answer = dialect.suggest_table_reshape(request)

    _assert_reshape_refused(
        answer, (ChangePointFallback.SUPPLY_FIELD,), "staging name", request.requested
    )


def test_reshape_without_a_backup_name_is_refused(dialect):
    request = TableReshapeRequest(
        ReshapeMode.RESHAPE,
        (_table("orders"),),
        (_table("orders"),),
        staging_names=("orders__stg",),
        column_mappings=((("id", "id"),),),
        requested=(ReshapeProperty.ROUTE,),
    )

    answer = dialect.suggest_table_reshape(request)

    _assert_reshape_refused(
        answer, (ChangePointFallback.SUPPLY_FIELD,), "backup name", request.requested
    )


def test_reshape_without_a_chunk_key_is_refused(dialect):
    request = TableReshapeRequest(
        ReshapeMode.RESHAPE,
        (_table("orders"),),
        (_table("orders"),),
        staging_names=("orders__stg",),
        backup_names=("orders__bak",),
        requested=(ReshapeProperty.ROUTE, ReshapeProperty.COPY),
    )

    answer = dialect.suggest_table_reshape(request)

    _assert_reshape_refused(
        answer, (ChangePointFallback.SUPPLY_FIELD,), "chunk key", request.requested
    )


def test_non_create_table_declaration_is_refused(dialect):
    request = TableReshapeRequest(
        ReshapeMode.RESHAPE,
        (_table("orders"),),
        (_table("orders"),),
        target_declarations=(object(),),
        staging_names=("orders__stg",),
        backup_names=("orders__bak",),
        column_mappings=((("id", "id"),),),
        requested=(ReshapeProperty.ROUTE,),
    )

    answer = dialect.suggest_table_reshape(request)

    _assert_reshape_refused(
        answer,
        (ChangePointFallback.SUPPLY_DECLARATION,),
        "CreateTableStatement",
        request.requested,
    )


def test_named_dependents_block_and_do_not_claim_enforcement(dialect):
    declaration = _declaration("orders", [("id", "BIGINT", True)])
    request = TableReshapeRequest(
        ReshapeMode.RESHAPE,
        (_table("orders"),),
        (_table("orders"),),
        target_declarations=(declaration,),
        staging_names=("orders__stg",),
        backup_names=("orders__bak",),
        column_mappings=((("id", "id"),),),
        dependents=(object(),),
        requested=(ReshapeProperty.ROUTE, ReshapeProperty.DEPENDENTS),
    )

    answer = dialect.suggest_table_reshape(request)

    _assert_reshape_valued(answer)
    assert answer.dependents_policy is DependentsPolicy.BLOCK
    assert "does not enforce constraints" in answer.reason
    assert answer.reports_cover(request.requested)
    assert all(report.honoured for report in answer.property_reports)


# ---------------------------------------------------------------------------
# Split: one swap and one copy per target
# ---------------------------------------------------------------------------


def test_split_shadow_carries_a_swap_and_copy_per_target(dialect):
    declarations = (
        _declaration("orders_2026_01", [("id", "BIGINT", True)]),
        _declaration("orders_2026_02", [("id", "BIGINT", True)]),
    )
    request = TableReshapeRequest(
        ReshapeMode.SPLIT,
        (_table("orders"),),
        (_table("orders_2026_01"), _table("orders_2026_02")),
        target_declarations=declarations,
        staging_names=("orders_2026_01__stg", "orders_2026_02__stg"),
        backup_names=("orders__bak",),
        column_mappings=((("id", "id"),), (("id", "id"),)),
        split_rules=(_rule(0), _rule(1)),
        requested=(
            ReshapeProperty.ROUTE,
            ReshapeProperty.SWAP,
            ReshapeProperty.COPY,
        ),
    )

    answer = dialect.suggest_table_reshape(request)

    _assert_reshape_valued(answer)
    assert answer.mode is ReshapeMode.SPLIT
    assert answer.route is ReshapeRoute.SPLIT_MERGE
    assert len(answer.swaps) == 2
    assert len(answer.copies) == 2
    assert all(swap.is_actionable for swap in answer.swaps)
    assert all(swap.strategy is SwapStrategy.NATIVE for swap in answer.swaps)
    assert all(swap.atomic is True and swap.window == "0" for swap in answer.swaps)
    assert all(copy.route is DataCopyRoute.INSERT_SELECT for copy in answer.copies)
    assert [statement.to_sql()[0] for statement in answer.copies[0].validation] == [
        'SELECT COUNT(*) FROM "orders" WHERE "bucket" = 0',
        'SELECT COUNT(*) FROM "orders_2026_01__stg"',
    ]
    assert _sql(answer.statements) == [
        'CREATE TABLE "orders_2026_01__stg" ("id" BIGINT PRIMARY KEY)',
        'INSERT INTO "orders_2026_01__stg" ("id") SELECT "id" FROM "orders" WHERE "bucket" = 0',
        'CREATE TABLE "orders_2026_02__stg" ("id" BIGINT PRIMARY KEY)',
        'INSERT INTO "orders_2026_02__stg" ("id") SELECT "id" FROM "orders" WHERE "bucket" = 1',
        'ALTER TABLE "orders" RENAME TO "orders__bak"',
    ]
    assert [statement.to_sql()[0] for swap in answer.swaps for statement in swap.statements] == [
        'ALTER TABLE "orders_2026_01__stg" RENAME TO "orders_2026_01"',
        'ALTER TABLE "orders_2026_02__stg" RENAME TO "orders_2026_02"',
    ]


def test_split_with_an_opaque_rule_is_refused(dialect):
    request = TableReshapeRequest(
        ReshapeMode.SPLIT,
        (_table("orders"),),
        (_table("orders_2026_01"), _table("orders_2026_02")),
        staging_names=("orders_2026_01__stg", "orders_2026_02__stg"),
        backup_names=("orders__bak",),
        column_mappings=((("id", "id"),), (("id", "id"),)),
        split_rules=(object(), object()),
        requested=(ReshapeProperty.ROUTE,),
    )

    answer = dialect.suggest_table_reshape(request)

    _assert_reshape_refused(
        answer,
        (ChangePointFallback.SUPPLY_DECLARATION,),
        "split rule",
        request.requested,
    )


def test_split_without_a_chunk_key_is_refused(dialect):
    request = TableReshapeRequest(
        ReshapeMode.SPLIT,
        (_table("orders"),),
        (_table("orders_2026_01"), _table("orders_2026_02")),
        staging_names=("orders_2026_01__stg", "orders_2026_02__stg"),
        backup_names=("orders__bak",),
        requested=(ReshapeProperty.ROUTE,),
    )

    answer = dialect.suggest_table_reshape(request)

    _assert_reshape_refused(
        answer, (ChangePointFallback.SUPPLY_FIELD,), "chunk key", request.requested
    )


# ---------------------------------------------------------------------------
# Merge: one swap for the target, one copy per source
# ---------------------------------------------------------------------------


def test_merge_shadow_carries_one_swap_and_copy_per_source(dialect):
    declaration = _declaration("orders", [("id", "BIGINT", True)])
    request = TableReshapeRequest(
        ReshapeMode.MERGE,
        (_table("orders_2026_01"), _table("orders_2026_02")),
        (_table("orders"),),
        target_declarations=(declaration,),
        staging_names=("orders__stg",),
        backup_names=("orders_2026_01__bak", "orders_2026_02__bak"),
        column_mappings=((("id", "id"),),),
        merge_rules=(None, None),
        requested=(
            ReshapeProperty.ROUTE,
            ReshapeProperty.SWAP,
            ReshapeProperty.COPY,
        ),
    )

    answer = dialect.suggest_table_reshape(request)

    _assert_reshape_valued(answer)
    assert answer.mode is ReshapeMode.MERGE
    assert answer.route is ReshapeRoute.SPLIT_MERGE
    assert len(answer.swaps) == 1
    assert len(answer.copies) == 2
    assert all(copy.route is DataCopyRoute.INSERT_SELECT for copy in answer.copies)
    assert _sql(answer.swaps[0].statements) == ['ALTER TABLE "orders__stg" RENAME TO "orders"']
    assert _sql(answer.statements) == [
        'CREATE TABLE "orders__stg" ("id" BIGINT PRIMARY KEY)',
        'INSERT INTO "orders__stg" ("id") SELECT "id" FROM "orders_2026_01"',
        'INSERT INTO "orders__stg" ("id") SELECT "id" FROM "orders_2026_02"',
        'ALTER TABLE "orders_2026_01" RENAME TO "orders_2026_01__bak"',
        'ALTER TABLE "orders_2026_02" RENAME TO "orders_2026_02__bak"',
    ]


def test_merge_with_an_opaque_rule_is_refused(dialect):
    request = TableReshapeRequest(
        ReshapeMode.MERGE,
        (_table("orders_2026_01"), _table("orders_2026_02")),
        (_table("orders"),),
        staging_names=("orders__stg",),
        backup_names=("orders_2026_01__bak", "orders_2026_02__bak"),
        column_mappings=((("id", "id"),),),
        merge_rules=(object(), None),
        requested=(ReshapeProperty.ROUTE,),
    )

    answer = dialect.suggest_table_reshape(request)

    _assert_reshape_refused(
        answer,
        (ChangePointFallback.SUPPLY_DECLARATION,),
        "merge rule",
        request.requested,
    )


def test_no_answer_is_absorbed(dialect):
    answers = [
        dialect.suggest_table_reshape(
            TableReshapeRequest(
                ReshapeMode.RESHAPE,
                (_table("orders"),),
                (_table("orders"),),
                staging_names=("orders__stg",),
                backup_names=("orders__bak",),
                column_mappings=((("id", "id"),),),
            )
        ),
        dialect.suggest_table_reshape(
            TableReshapeRequest(
                ReshapeMode.RESHAPE,
                (_table("orders"),),
                (_table("orders"),),
                strategy=ReshapeStrategy.NATIVE,
            )
        ),
        dialect.suggest_table_swap(
            TableSwapRequest(staging_name="orders__stg", final_name="orders")
        ),
        dialect.suggest_data_copy(
            DataCopyRequest(source=_table("orders"), target=_table("orders__stg"))
        ),
    ]

    for answer in answers:
        assert answer.state in (
            SuggestionValueState.VALUED,
            SuggestionValueState.ABSENT,
        )
        assert answer.state is not SuggestionValueState.ABSORBED
