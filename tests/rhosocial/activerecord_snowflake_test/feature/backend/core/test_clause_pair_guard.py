# tests/rhosocial/activerecord_snowflake_test/feature/backend/core/test_clause_pair_guard.py
"""Guard: every clause-parameter pair this dialect consumes is answerable.

The round's rule (core commit 438b7aa): each spellable alternative of a
two-spelling clause has its own parameter; "unspecified" is the state where
neither is set; setting both raises ``ValueError`` at construction. A formatter
that reads such a pair must answer *every* state: render the requested spelling
when the dialect can express it, refuse by name when it cannot. A state that
collapses into "unspecified" is a silent drop and fails here.

This file is the Snowflake counterpart of core's
``test_clause_pair_guard.py``. Core's guard renders through ``DummyDialect``,
which declares every capability ``True``, so it proves the *formatters* answer
each spelling. This one renders through ``SnowflakeDialect``, whose probes
answer ``False`` for several options, so it proves the *dialect* answers each
spelling too -- rendered where Snowflake's grammar has the words, refused by
name where it does not. Both halves are needed: a dialect probe that says
``False`` while its formatter silently ignores the request would pass core's
guard and still hand the caller a statement that lost a clause.

How the four states are compared
================================

Each case declares the expected outcome of each state as an *outcome
signature*: ``("rendered", sql)``, ``("refused", feature_name)``, or
``("value-error", message)``. The guard asserts:

* neither parameter -> the declared "neither" outcome (for a rendered
  outcome, neither spelling appears in the SQL);
* parameter A -> A's outcome; when rendered, A's spelling appears and B's
  does not (and vice versa), matched as regexes so ``ORDER`` is not read out
  of ``NOORDER``;
* both parameters -> ``ValueError`` with the exact mutual-exclusion message;
* the four signatures are pairwise distinct, except for the one declared
  shape where they cannot be: a pair whose *both* spellings the dialect
  cannot express is answered with the same refusal for A and B
  (``same_refusal_ok``). That is the dialect's one answer for the whole
  clause, not a collision between two answers; the guard still requires the
  refusal to differ from "neither".

Mandatory pairs (``AlterConstraintAction.enforced`` / ``not_enforced``) have no
"neither" state at all: the action *is* the keyword. They are guarded by
:class:`MandatoryPairCase`, which requires "neither" and "both" to be refused
(``TypeError`` where the clause is judged at render time, ``ValueError`` where
it is still judged in ``__init__``) and each requested spelling to be answered
(rendered or refused by name) rather than dropped.

Not server-verified
===================

There is no Snowflake instance on this machine and CI has none. Every
expectation here is render-only: the SQL strings and feature names are
compared with the Snowflake reference pages cited in the sibling test files
(``test_sequence_ddl.py``, ``test_identity_column.py``, ``test_pivot_unpivot.py``,
``test_routine.py``, ``test_undrop_clone_materialized_view.py``) and, for the
newly-gated master probes, the ``WITH`` construct page, ``CREATE TABLE``,
``CREATE MATERIALIZED VIEW``, ``TRUNCATE TABLE`` and ``BEGIN`` command pages,
not with a server's answer.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable, Optional, Tuple

import pytest

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError
from rhosocial.activerecord.backend.expression.column_types.column import Column
from rhosocial.activerecord.backend.expression.objects import (
    MaterializedView,
    Schema,
    Sequence,
    Table,
    View,
)
from rhosocial.activerecord.backend.expression.sources.query_sources import CTEClause
from rhosocial.activerecord.backend.expression.statements.ddl_alter import (
    AlterConstraintAction,
)
from rhosocial.activerecord.backend.expression.statements.ddl_schema import (
    DropSchemaStatement,
)
from rhosocial.activerecord.backend.expression.statements.ddl_sequence import (
    AlterSequenceStatement,
    CreateSequenceStatement,
)
from rhosocial.activerecord.backend.expression.statements.ddl_table import (
    CreateTableAsStatement,
    DropTableStatement,
    IdentityClause,
    TableCheckConstraint,
)
from rhosocial.activerecord.backend.expression.statements.ddl_truncate import (
    TruncateStatement,
)
from rhosocial.activerecord.backend.expression.statements.ddl_view import (
    CreateMaterializedViewStatement,
    DropMaterializedViewStatement,
    DropViewStatement,
    RefreshMaterializedViewStatement,
)
from rhosocial.activerecord.backend.expression.statements.dql import QueryStatement
from rhosocial.activerecord.backend.expression.statements.transaction import (
    BeginTransactionStatement,
    SetTransactionStatement,
)
from rhosocial.activerecord.backend.impl.snowflake.dialect import SnowflakeDialect
from rhosocial.activerecord.backend.impl.snowflake.expression.statements.ddl.routine import (
    SnowflakeCreateFunctionStatement,
)
from rhosocial.activerecord.backend.impl.snowflake.expression.operators.pivot import (
    SnowflakeUnpivotExpression,
)
from rhosocial.activerecord.backend.impl.snowflake.mixins import (
    SnowflakeCapabilityMixin,
    SnowflakeMaterializedViewMixin,
    SnowflakeTransactionMixin,
    SnowflakeTruncateMixin,
)

DIALECT_VERSION = (8, 0, 0)

#: ``("rendered", sql)`` / ``("refused", feature_name)`` / ``("value-error", fragment)``
Outcome = Tuple[str, str]


def _dialect() -> SnowflakeDialect:
    return SnowflakeDialect(version=DIALECT_VERSION)


def _table(d, name="t"):
    return Table(d, name)


def _query(d):
    return QueryStatement(d, select=[Column(d, "id")], from_=_table(d))


def _render(build: Callable[[], object]) -> Outcome:
    """Build one state, then render it; a refusal is an outcome, not a failure.

    A malformed pair can be judged in either phase: some nodes still raise
    ``ValueError`` in ``__init__``, while the ones that collect their payload
    at construction judge it in the formatter's ``validate()`` call and raise
    from ``to_sql()``. Build first, then classify the render, so both phases
    answer the same outcome channel. ``TypeError`` is kept separate: it is
    where a node answers a payload/caller error at render time.
    """
    try:
        expr = build()
    except ValueError as exc:
        return ("value-error", str(exc))
    try:
        sql, _params = expr.to_sql()
    except UnsupportedFeatureError as exc:
        return ("refused", exc.feature_name)
    except TypeError as exc:
        return ("type-error", str(exc))
    except ValueError as exc:
        return ("value-error", str(exc))
    return ("rendered", sql)


@dataclass(frozen=True)
class PairCase:
    """One optional two-spelling clause, with the four states' expectations."""

    case_id: str
    build: Callable[..., object]
    a: str
    b: str
    neither: Outcome
    a_outcome: Outcome
    b_outcome: Outcome
    a_pattern: Optional[str] = None
    b_pattern: Optional[str] = None
    a_value: object = True
    b_value: object = True
    same_refusal_ok: bool = False
    note: str = ""

    def render(self, d, **kw) -> Outcome:
        return _render(lambda: self.build(d, **kw))

    def check_spelling(self, sql: str, mine: Optional[str], other: Optional[str], label: str) -> None:
        if mine is not None:
            assert re.search(mine, sql), (
                f"{self.case_id}: {label} was rendered but its spelling {mine!r} "
                f"does not appear: {sql!r}"
            )
        if other is not None:
            assert not re.search(other, sql), (
                f"{self.case_id}: {label} was rendered but the other spelling "
                f"{other!r} also appears: {sql!r}"
            )


PAIR_CASES: Tuple[PairCase, ...] = (
    # ---------------------------------------------------------- sequences --
    PairCase(
        "CreateSequenceStatement.cycle",
        lambda d, **kw: CreateSequenceStatement(d, Sequence(d, "s"), **kw),
        "cycle",
        "no_cycle",
        ("rendered", 'CREATE SEQUENCE "s"'),
        ("refused", "SEQUENCE CYCLE"),
        ("refused", "SEQUENCE CYCLE"),
        same_refusal_ok=True,
        note="Snowflake has neither CYCLE nor NO CYCLE; both requests are refused by name.",
    ),
    PairCase(
        "CreateSequenceStatement.order",
        lambda d, **kw: CreateSequenceStatement(d, Sequence(d, "s"), **kw),
        "order",
        "no_order",
        ("rendered", 'CREATE SEQUENCE "s"'),
        ("rendered", 'CREATE SEQUENCE "s" ORDER'),
        ("rendered", 'CREATE SEQUENCE "s" NOORDER'),
        a_pattern=r"(?<!NO)ORDER\b",
        b_pattern=r"NOORDER\b",
        note="CREATE SEQUENCE [ { ORDER | NOORDER } ].",
    ),
    PairCase(
        "CreateSequenceStatement.cache",
        lambda d, **kw: CreateSequenceStatement(d, Sequence(d, "s"), **kw),
        "cache",
        "no_cache",
        ("rendered", 'CREATE SEQUENCE "s"'),
        ("refused", "SEQUENCE CACHE"),
        ("refused", "SEQUENCE CACHE"),
        a_value=10,
        same_refusal_ok=True,
        note="Snowflake has no CACHE clause on sequences.",
    ),
    PairCase(
        "AlterSequenceStatement.cycle",
        lambda d, **kw: AlterSequenceStatement(d, Sequence(d, "s"), **kw),
        "cycle",
        "no_cycle",
        ("rendered", 'ALTER SEQUENCE "s"'),
        ("refused", "ALTER SEQUENCE CYCLE"),
        ("refused", "ALTER SEQUENCE CYCLE"),
        same_refusal_ok=True,
    ),
    PairCase(
        "AlterSequenceStatement.order",
        lambda d, **kw: AlterSequenceStatement(d, Sequence(d, "s"), **kw),
        "order",
        "no_order",
        ("rendered", 'ALTER SEQUENCE "s"'),
        ("rendered", 'ALTER SEQUENCE "s" ORDER'),
        ("rendered", 'ALTER SEQUENCE "s" NOORDER'),
        a_pattern=r"(?<!NO)ORDER\b",
        b_pattern=r"NOORDER\b",
        note="ALTER SEQUENCE ... SET [ { ORDER | NOORDER } ].",
    ),
    PairCase(
        "AlterSequenceStatement.cache",
        lambda d, **kw: AlterSequenceStatement(d, Sequence(d, "s"), **kw),
        "cache",
        "no_cache",
        ("rendered", 'ALTER SEQUENCE "s"'),
        ("refused", "ALTER SEQUENCE CACHE"),
        ("refused", "ALTER SEQUENCE CACHE"),
        a_value=10,
        same_refusal_ok=True,
    ),
    # ----------------------------------------------------------- identity --
    PairCase(
        "IdentityClause.cycle",
        lambda d, **kw: IdentityClause(d, **kw),
        "cycle",
        "no_cycle",
        ("rendered", " IDENTITY(1, 1)"),
        ("refused", "IDENTITY CYCLE"),
        ("refused", "IDENTITY CYCLE"),
        same_refusal_ok=True,
    ),
    PairCase(
        "IdentityClause.order",
        lambda d, **kw: IdentityClause(d, **kw),
        "order",
        "no_order",
        ("rendered", " IDENTITY(1, 1)"),
        ("rendered", " IDENTITY(1, 1) ORDER"),
        ("rendered", " IDENTITY(1, 1) NOORDER"),
        a_pattern=r"(?<!NO)ORDER\b",
        b_pattern=r"NOORDER\b",
        note="IDENTITY [ ( start , step ) ] [ ORDER | NOORDER ].",
    ),
    PairCase(
        "IdentityClause.cache",
        lambda d, **kw: IdentityClause(d, **kw),
        "cache",
        "no_cache",
        ("rendered", " IDENTITY(1, 1)"),
        ("refused", "IDENTITY CACHE"),
        ("refused", "IDENTITY CACHE"),
        a_value=10,
        same_refusal_ok=True,
    ),
    # ------------------------------------------------------- drop family --
    PairCase(
        "DropSchemaStatement.cascade",
        lambda d, **kw: DropSchemaStatement(d, Schema(d, "s"), **kw),
        "cascade",
        "restrict",
        ("rendered", 'DROP SCHEMA "s"'),
        ("rendered", 'DROP SCHEMA "s" CASCADE'),
        ("rendered", 'DROP SCHEMA "s" RESTRICT'),
        a_pattern=r"\bCASCADE\b",
        b_pattern=r"\bRESTRICT\b",
        note="DROP SCHEMA [ CASCADE | RESTRICT ]; Snowflake accepts both.",
    ),
    PairCase(
        "DropTableStatement.cascade",
        lambda d, **kw: DropTableStatement(d, _table(d), **kw),
        "cascade",
        "restrict",
        ("rendered", 'DROP TABLE "t"'),
        ("refused", "DROP TABLE ... CASCADE"),
        ("rendered", 'DROP TABLE "t" RESTRICT'),
        b_pattern=r"\bRESTRICT\b",
        note=(
            "The dialect declares supports_drop_table_cascade() False, so CASCADE "
            "is refused by name; RESTRICT renders. The refusal is pinned so a "
            "future change to that pre-existing probe is visible here."
        ),
    ),
    PairCase(
        "DropViewStatement.cascade",
        lambda d, **kw: DropViewStatement(d, View(d, "v"), **kw),
        "cascade",
        "restrict",
        ("rendered", 'DROP VIEW "v"'),
        ("refused", "DROP VIEW CASCADE"),
        ("refused", "DROP VIEW RESTRICT"),
        note="The DROP VIEW reference has neither keyword; both are refused by name.",
    ),
    PairCase(
        "DropMaterializedViewStatement.cascade",
        lambda d, **kw: DropMaterializedViewStatement(d, MaterializedView(d, "mv"), **kw),
        "cascade",
        "restrict",
        ("rendered", 'DROP MATERIALIZED VIEW "mv"'),
        ("rendered", 'DROP MATERIALIZED VIEW "mv" CASCADE'),
        ("refused", "DROP MATERIALIZED VIEW RESTRICT"),
        a_pattern=r"\bCASCADE\b",
        note=(
            "CASCADE is rendered by core's shared formatter, which has no cascade "
            "probe; RESTRICT is gated by the dialect's new "
            "supports_materialized_view_restrict() (False). The reference page has "
            "neither keyword -- reported, not fixed here."
        ),
    ),
    # ----------------------------------------------------------- truncate --
    PairCase(
        "TruncateStatement.cascade",
        lambda d, **kw: TruncateStatement(d, _table(d), **kw),
        "cascade",
        "restrict",
        ("rendered", 'TRUNCATE TABLE "t"'),
        ("refused", "TRUNCATE ... CASCADE"),
        ("refused", "TRUNCATE ... RESTRICT"),
        note="The TRUNCATE reference has neither keyword; both are refused by name.",
    ),
    PairCase(
        "TruncateStatement.restart_identity",
        lambda d, **kw: TruncateStatement(d, _table(d), **kw),
        "restart_identity",
        "continue_identity",
        ("rendered", 'TRUNCATE TABLE "t"'),
        ("refused", "TRUNCATE ... RESTART IDENTITY"),
        ("refused", "TRUNCATE ... CONTINUE IDENTITY"),
        note="The TRUNCATE reference has no identity clause; both are refused by name.",
    ),
    # ------------------------------------------ newly-gated master probes --
    # Core made three previously-decorative probes load-bearing and added a
    # fourth for the transaction wait pair. This dialect declares all four, so
    # the pairs they gate are in scope here: each spelling is answered, never
    # dropped, and the answers are pinned to the reference grammar.
    PairCase(
        "CreateTableAsStatement.with_data",
        lambda d, **kw: CreateTableAsStatement(d, _table(d), _query(d), **kw),
        "with_data",
        "no_data",
        ("rendered", 'CREATE TABLE "t" AS SELECT "id" FROM "t"'),
        ("refused", "WITH DATA"),
        ("refused", "WITH NO DATA"),
        a_pattern=r"WITH DATA\b",
        b_pattern=r"WITH NO DATA\b",
        note=(
            "Snowflake's CTAS grammar ends at AS <query>; "
            "supports_with_data_clause() answers False and both spellings are "
            "refused by name. "
            "https://docs.snowflake.com/en/sql-reference/sql/create-table"
        ),
    ),
    PairCase(
        "CTEClause.materialized",
        lambda d, **kw: CTEClause(d, "c", _query(d), **kw),
        "materialized",
        "not_materialized",
        ("rendered", '"c" AS (SELECT "id" FROM "t")'),
        ("refused", "MATERIALIZED CTE"),
        ("refused", "NOT MATERIALIZED CTE"),
        a_pattern=r"(?<!NOT )MATERIALIZED\b",
        b_pattern=r"NOT MATERIALIZED\b",
        note=(
            "The WITH grammar is <cte_name> AS (SELECT ...), plus RECURSIVE "
            "for the recursive form; there is no [NOT] MATERIALIZED hint. "
            "https://docs.snowflake.com/en/sql-reference/constructs/with"
        ),
    ),
    # ---------------------------------------------- dialect-owned clauses --
    PairCase(
        "SnowflakeUnpivotExpression.include_nulls",
        lambda d, **kw: SnowflakeUnpivotExpression(
            d, value_column="v", pivot_column="k", columns=["a", "b"], **kw
        ),
        "include_nulls",
        "exclude_nulls",
        ("rendered", 'UNPIVOT ("v" FOR "k" IN ("a", "b"))'),
        ("rendered", 'UNPIVOT INCLUDE NULLS ("v" FOR "k" IN ("a", "b"))'),
        ("rendered", 'UNPIVOT EXCLUDE NULLS ("v" FOR "k" IN ("a", "b"))'),
        a_pattern=r"\bINCLUDE NULLS\b",
        b_pattern=r"\bEXCLUDE NULLS\b",
        note="UNPIVOT [ { INCLUDE | EXCLUDE } NULLS ]; omitting it is legal (default EXCLUDE).",
    ),
    PairCase(
        "SnowflakeCreateFunctionStatement.immutable",
        lambda d, **kw: SnowflakeCreateFunctionStatement(
            d, "f", returns="NUMBER", body="SELECT 1", **kw
        ),
        "immutable",
        "volatile",
        ("rendered", 'CREATE FUNCTION "f" () RETURNS NUMBER LANGUAGE SQL AS $$ SELECT 1 $$'),
        (
            "rendered",
            'CREATE FUNCTION "f" () RETURNS NUMBER LANGUAGE SQL IMMUTABLE AS $$ SELECT 1 $$',
        ),
        (
            "rendered",
            'CREATE FUNCTION "f" () RETURNS NUMBER LANGUAGE SQL VOLATILE AS $$ SELECT 1 $$',
        ),
        a_pattern=r"\bIMMUTABLE\b",
        b_pattern=r"\bVOLATILE\b",
        note="CREATE FUNCTION ... [ { VOLATILE | IMMUTABLE } ]; default VOLATILE.",
    ),
    PairCase(
        "CreateMaterializedViewStatement.with_data",
        lambda d, **kw: CreateMaterializedViewStatement(
            d, MaterializedView(d, "mv"), _query(d), **kw
        ),
        "with_data",
        "no_data",
        ("rendered", 'CREATE MATERIALIZED VIEW "mv" AS SELECT "id" FROM "t"'),
        ("refused", "MATERIALIZED VIEW WITH [NO] DATA"),
        ("refused", "MATERIALIZED VIEW WITH [NO] DATA"),
        same_refusal_ok=True,
        note=(
            "Snowflake has no WITH [NO] DATA: the view is created empty and filled "
            "in the background. Both spellings are refused by name instead of "
            "silently dropped."
        ),
    ),
    PairCase(
        "BeginTransactionStatement.deferrable",
        lambda d, **kw: BeginTransactionStatement(d, **kw),
        "deferrable",
        "not_deferrable",
        ("rendered", "BEGIN"),
        ("refused", "BEGIN TRANSACTION DEFERRABLE"),
        ("refused", "BEGIN TRANSACTION NOT DEFERRABLE"),
        note="Snowflake declares supports_deferrable_transaction() False; both spellings refuse.",
    ),
    # Snowflake's BEGIN has no WAIT / NO WAIT clause, and there is no SET
    # TRANSACTION statement at all. The pair must refuse by name through
    # supports_transaction_wait() rather than be silently dropped.
    PairCase(
        "BeginTransactionStatement.wait",
        lambda d, **kw: BeginTransactionStatement(d, **kw),
        "wait",
        "no_wait",
        ("rendered", "BEGIN"),
        ("refused", "BEGIN TRANSACTION WAIT"),
        ("refused", "BEGIN TRANSACTION NO WAIT"),
        a_pattern=r"(?<!NO )WAIT\b",
        b_pattern=r"NO WAIT\b",
        note=(
            "BEGIN [ { WORK | TRANSACTION } ] [ NAME <name> ]; no lock-wait "
            "clause. https://docs.snowflake.com/en/sql-reference/sql/begin"
        ),
    ),
    PairCase(
        "SetTransactionStatement.wait",
        lambda d, **kw: SetTransactionStatement(d, **kw),
        "wait",
        "no_wait",
        ("rendered", ""),
        ("refused", "SET TRANSACTION WAIT"),
        ("refused", "SET TRANSACTION NO WAIT"),
        a_pattern=r"(?<!NO )WAIT\b",
        b_pattern=r"NO WAIT\b",
        note=(
            "Snowflake has no SET TRANSACTION statement; the empty rendering "
            "is the dialect's one answer for the statement itself, and the "
            "wait pair is still refused by name."
        ),
    ),
)

PAIR_IDS = [case.case_id for case in PAIR_CASES]


class TestFourStatesArePairwiseDistinguishable:
    """Every pair the dialect consumes answers all four states distinctly."""

    @pytest.mark.parametrize("case", PAIR_CASES, ids=PAIR_IDS)
    def test_neither_set_renders_neither_spelling(self, case):
        outcome = case.render(_dialect())
        assert outcome == case.neither, (
            f"{case.case_id}: neither parameter set -> {outcome!r}, "
            f"expected {case.neither!r}"
        )
        if outcome[0] == "rendered":
            sql = outcome[1]
            for pattern, label in ((case.a_pattern, case.a), (case.b_pattern, case.b)):
                if pattern is not None:
                    assert not re.search(pattern, sql), (
                        f"{case.case_id}: with neither parameter set the SQL still "
                        f"spells {label!r}: {sql!r}"
                    )

    @pytest.mark.parametrize("case", PAIR_CASES, ids=PAIR_IDS)
    def test_a_set_answers_a_only(self, case):
        outcome = case.render(_dialect(), **{case.a: case.a_value})
        assert outcome == case.a_outcome, (
            f"{case.case_id}: {case.a!r} -> {outcome!r}, expected {case.a_outcome!r}"
        )
        if outcome[0] == "rendered":
            case.check_spelling(outcome[1], case.a_pattern, case.b_pattern, repr(case.a))

    @pytest.mark.parametrize("case", PAIR_CASES, ids=PAIR_IDS)
    def test_b_set_answers_b_only(self, case):
        outcome = case.render(_dialect(), **{case.b: case.b_value})
        assert outcome == case.b_outcome, (
            f"{case.case_id}: {case.b!r} -> {outcome!r}, expected {case.b_outcome!r}"
        )
        if outcome[0] == "rendered":
            case.check_spelling(outcome[1], case.b_pattern, case.a_pattern, repr(case.b))

    @pytest.mark.parametrize("case", PAIR_CASES, ids=PAIR_IDS)
    def test_both_set_is_refused_at_construction(self, case):
        outcome = case.render(_dialect(), **{case.a: case.a_value, case.b: case.b_value})
        assert outcome[0] == "value-error", (
            f"{case.case_id}: setting both {case.a!r} and {case.b!r} -> {outcome!r}; "
            f"expected a construction-time ValueError"
        )
        assert f"{case.a} and {case.b} are mutually exclusive options" in outcome[1], (
            f"{case.case_id}: both-set message did not name the pair: {outcome[1]!r}"
        )

    @pytest.mark.parametrize("case", PAIR_CASES, ids=PAIR_IDS)
    def test_the_four_states_are_pairwise_distinguishable(self, case):
        d = _dialect()
        outcomes = [
            case.render(d),
            case.render(d, **{case.a: case.a_value}),
            case.render(d, **{case.b: case.b_value}),
            case.render(d, **{case.a: case.a_value, case.b: case.b_value}),
        ]
        signatures = set(outcomes)
        expected = 3 if case.same_refusal_ok else 4
        assert len(signatures) == expected, (
            f"{case.case_id}: the four states produced {len(signatures)} distinct "
            f"outcomes, expected {expected}: {outcomes!r}"
        )
        if case.same_refusal_ok:
            a_outcome, b_outcome = outcomes[1], outcomes[2]
            assert a_outcome == b_outcome == case.a_outcome, (
                f"{case.case_id}: same_refusal_ok is declared, but A and B do not "
                f"share the declared refusal: {a_outcome!r} / {b_outcome!r}"
            )
        else:
            assert outcomes[1] != outcomes[2], (
                f"{case.case_id}: A and B collapsed to the same outcome: "
                f"{outcomes[1]!r}"
            )


@dataclass(frozen=True)
class MandatoryPairCase:
    """A pair with no "neither" state: the clause *is* one of the two spellings."""

    case_id: str
    build: Callable[..., object]
    a: str
    b: str
    neither_fragment: str
    a_outcome: Outcome
    b_outcome: Outcome
    note: str = ""
    #: The outcome kind the pair's grammar refusal answers with. A clause
    #: judged at render time answers ``type-error``; one still judged in
    #: ``__init__`` answers ``value-error``.
    refusal: str = "value-error"


MANDATORY_CASES: Tuple[MandatoryPairCase, ...] = (
    MandatoryPairCase(
        "AlterConstraintAction.enforced",
        lambda d, **kw: AlterConstraintAction(
            d, "c", constraint_kind=TableCheckConstraint, **kw
        ),
        "enforced",
        "not_enforced",
        "AlterConstraintAction requires exactly one of",
        ("refused", "ALTER CONSTRAINT ENFORCED/NOT ENFORCED"),
        ("refused", "ALTER CONSTRAINT ENFORCED/NOT ENFORCED"),
        note=(
            "Snowflake declares supports_alter_constraint_enforced() False; both "
            "spellings are refused by name, neither is dropped."
        ),
        # Core judges this action's grammar at render time.
        refusal="type-error",
    ),
)

MANDATORY_IDS = [case.case_id for case in MANDATORY_CASES]


class TestMandatoryPairs:
    """A mandatory pair: neither and both raise; each spelling is answered."""

    @pytest.mark.parametrize("case", MANDATORY_CASES, ids=MANDATORY_IDS)
    def test_neither_set_is_refused(self, case):
        outcome = _render(lambda: case.build(_dialect()))
        assert outcome[0] == case.refusal, f"{case.case_id}: {outcome!r}"
        assert case.neither_fragment in outcome[1], f"{case.case_id}: {outcome[1]!r}"

    @pytest.mark.parametrize("case", MANDATORY_CASES, ids=MANDATORY_IDS)
    def test_each_spelling_is_answered(self, case):
        for param, expected in ((case.a, case.a_outcome), (case.b, case.b_outcome)):
            outcome = _render(lambda p=param: case.build(_dialect(), **{p: True}))
            assert outcome == expected, (
                f"{case.case_id}: {param!r} -> {outcome!r}, expected {expected!r}"
            )

    @pytest.mark.parametrize("case", MANDATORY_CASES, ids=MANDATORY_IDS)
    def test_both_set_is_refused(self, case):
        outcome = _render(lambda: case.build(_dialect(), **{case.a: True, case.b: True}))
        assert outcome[0] == case.refusal, f"{case.case_id}: {outcome!r}"
        assert f"{case.a} and {case.b} are mutually exclusive options" in outcome[1], (
            f"{case.case_id}: {outcome[1]!r}"
        )


class TestNewlyGatedMasterProbes:
    """The four master probes core's new gates consult, and Snowflake's answers.

    Core commit c4d6adc made three previously-decorative probes load-bearing --
    ``supports_materialized_cte`` on ``format_cte_clause``,
    ``supports_truncate`` on ``format_truncate_statement``, and the new
    ``supports_with_data_clause`` on CTAS / CREATE MATERIALIZED VIEW / REFRESH
    MATERIALIZED VIEW -- and added ``supports_transaction_wait`` for the new
    ``wait`` / ``no_wait`` pair on the two transaction expressions.

    An answer inherited from a shared default is not a decision, so each probe
    is declared by a Snowflake mixin here and pinned. Not server-verified:
    there is no Snowflake instance; every expectation is render-only and
    follows the reference pages cited on each declaration.
    """

    def test_the_declarations_live_on_the_snowflake_mixins(self):
        """A probe inherited from a core default is not a declaration."""
        for mixin, name in (
            (SnowflakeCapabilityMixin, "supports_materialized_cte"),
            (SnowflakeMaterializedViewMixin, "supports_with_data_clause"),
            (SnowflakeTruncateMixin, "supports_truncate"),
            (SnowflakeTransactionMixin, "supports_transaction_wait"),
        ):
            assert name in mixin.__dict__, (
                f"{mixin.__name__}.{name} is inherited, not declared"
            )

    def test_probe_answers(self):
        d = _dialect()
        assert d.supports_materialized_cte() is False
        assert d.supports_with_data_clause() is False
        assert d.supports_truncate() is True
        assert d.supports_transaction_wait() is False

    def test_materialized_cte_is_refused_by_name(self):
        d = _dialect()
        for kw, feature in (
            ({"materialized": True}, "MATERIALIZED CTE"),
            ({"not_materialized": True}, "NOT MATERIALIZED CTE"),
        ):
            with pytest.raises(UnsupportedFeatureError) as exc_info:
                CTEClause(d, "c", _query(d), **kw).to_sql()
            assert exc_info.value.feature_name == feature
            assert exc_info.value.dialect_name == "Snowflake"
        # Neither spelling requested: the probe is not consulted, nothing refused.
        sql, _params = CTEClause(d, "c", _query(d)).to_sql()
        assert "MATERIALIZED" not in sql

    def test_with_data_is_refused_by_name_on_every_consumer(self):
        d = _dialect()
        for kw, feature in (
            ({"with_data": True}, "WITH DATA"),
            ({"no_data": True}, "WITH NO DATA"),
        ):
            with pytest.raises(UnsupportedFeatureError) as exc_info:
                CreateTableAsStatement(d, _table(d), _query(d), **kw).to_sql()
            assert exc_info.value.feature_name == feature
            assert exc_info.value.dialect_name == "Snowflake"
        # CREATE MATERIALIZED VIEW refuses through Snowflake's own formatter,
        # with the dialect's own feature name (the view is filled in the
        # background; the page's WITH DATA token belongs to the unrelated
        # WITH DATA METRIC FUNCTION clause).
        for kw in ({"with_data": True}, {"no_data": True}):
            with pytest.raises(UnsupportedFeatureError) as exc_info:
                CreateMaterializedViewStatement(
                    d, MaterializedView(d, "mv"), _query(d), **kw
                ).to_sql()
            assert exc_info.value.feature_name == "MATERIALIZED VIEW WITH [NO] DATA"
            assert exc_info.value.dialect_name == "Snowflake"
        # REFRESH MATERIALIZED VIEW does not exist in Snowflake; the statement
        # is refused before the clause is read.
        for kw in ({}, {"with_data": True}, {"no_data": True}):
            with pytest.raises(UnsupportedFeatureError) as exc_info:
                RefreshMaterializedViewStatement(
                    d, MaterializedView(d, "mv"), **kw
                ).to_sql()
            assert exc_info.value.feature_name == "REFRESH MATERIALIZED VIEW"
            assert exc_info.value.dialect_name == "Snowflake"

    def test_truncate_renders_and_its_probe_gates_its_own_formatter(self):
        d = _dialect()
        assert d.supports_truncate() is True
        sql, _params = TruncateStatement(d, _table(d)).to_sql()
        assert sql == 'TRUNCATE TABLE "t"'

        class _NoTruncate(SnowflakeDialect):
            def supports_truncate(self) -> bool:
                return False

        nd = _NoTruncate()
        with pytest.raises(UnsupportedFeatureError) as exc_info:
            TruncateStatement(nd, _table(nd)).to_sql()
        assert exc_info.value.feature_name == "TRUNCATE"

    def test_wait_pair_refuses_by_name_on_every_transaction_statement(self):
        d = _dialect()
        for build, feature in (
            (
                lambda: BeginTransactionStatement(d, wait=True),
                "BEGIN TRANSACTION WAIT",
            ),
            (
                lambda: BeginTransactionStatement(d, no_wait=True),
                "BEGIN TRANSACTION NO WAIT",
            ),
            (
                lambda: SetTransactionStatement(d, wait=True),
                "SET TRANSACTION WAIT",
            ),
            (
                lambda: SetTransactionStatement(d, no_wait=True),
                "SET TRANSACTION NO WAIT",
            ),
        ):
            with pytest.raises(UnsupportedFeatureError) as exc_info:
                build().to_sql()
            assert exc_info.value.feature_name == feature
            assert exc_info.value.dialect_name == "Snowflake"


class TestGuardIsNotVacuous:
    """The guard's own lists and channels cannot pass by accident."""

    def test_case_ids_are_distinct(self):
        ids = PAIR_IDS + MANDATORY_IDS
        assert len(ids) == len(set(ids)), f"duplicate case ids: {ids}"

    def test_every_pair_has_two_distinct_parameters(self):
        for case in PAIR_CASES:
            assert case.a != case.b, case.case_id

    def test_every_consumed_pair_is_covered(self):
        """The pairs this backend's formatters and probes consume.

        The set is stated so a pair cannot leave the guard silently. Pairs
        consumed only by core's shared formatters with no Snowflake probe
        override (SetOperation ``all_``/``distinct`` and the constraint
        classes' deferral/enforcement) are covered by core's
        ``test_clause_pair_guard.py`` and are deliberately not duplicated
        here; the report lists them as inherited.
        """
        expected = {
            "CreateSequenceStatement.cycle",
            "CreateSequenceStatement.order",
            "CreateSequenceStatement.cache",
            "AlterSequenceStatement.cycle",
            "AlterSequenceStatement.order",
            "AlterSequenceStatement.cache",
            "IdentityClause.cycle",
            "IdentityClause.order",
            "IdentityClause.cache",
            "DropSchemaStatement.cascade",
            "DropTableStatement.cascade",
            "DropViewStatement.cascade",
            "DropMaterializedViewStatement.cascade",
            "TruncateStatement.cascade",
            "TruncateStatement.restart_identity",
            "CreateTableAsStatement.with_data",
            "CTEClause.materialized",
            "SnowflakeUnpivotExpression.include_nulls",
            "SnowflakeCreateFunctionStatement.immutable",
            "CreateMaterializedViewStatement.with_data",
            "BeginTransactionStatement.deferrable",
            "BeginTransactionStatement.wait",
            "SetTransactionStatement.wait",
        }
        covered = {case.case_id for case in PAIR_CASES}
        assert expected == covered, (
            f"pairs in scope but not guarded: {sorted(expected - covered)}; "
            f"guarded but not in scope: {sorted(covered - expected)}"
        )
        assert {case.case_id for case in MANDATORY_CASES} == {"AlterConstraintAction.enforced"}


class TestSentinels:
    """Each assertion channel is shown rejecting a deliberately wrong claim.

    A guard that has never been seen to fail is not evidence. These feed the
    channels a wrong claim and require the channel to reject it.
    """

    def test_wrong_expected_sql_is_rejected(self):
        d = _dialect()
        sql = CreateSequenceStatement(d, Sequence(d, "s"), no_order=True).to_sql()[0]
        with pytest.raises(AssertionError):
            assert sql == 'CREATE SEQUENCE "s" ORDER'

    def test_wrong_expected_feature_name_is_rejected(self):
        d = _dialect()
        with pytest.raises(AssertionError):
            with pytest.raises(UnsupportedFeatureError) as exc_info:
                CreateSequenceStatement(d, Sequence(d, "s"), no_cycle=True).to_sql()
            assert exc_info.value.feature_name == "SEQUENCE ORDER"

    def test_wrong_collision_claim_is_rejected(self):
        """The before/after channel: unspecified and no_order must NOT collide."""
        d = _dialect()
        with pytest.raises(AssertionError):
            assert (
                CreateSequenceStatement(d, Sequence(d, "s")).to_sql()[0]
                == CreateSequenceStatement(d, Sequence(d, "s"), no_order=True).to_sql()[0]
            )

    def test_wrong_unpivot_default_claim_is_rejected(self):
        """The measured collision: unspecified must not spell EXCLUDE NULLS."""
        d = _dialect()
        sql = SnowflakeUnpivotExpression(
            d, value_column="v", pivot_column="k", columns=["a", "b"]
        ).to_sql()[0]
        with pytest.raises(AssertionError):
            assert sql == 'UNPIVOT EXCLUDE NULLS ("v" FOR "k" IN ("a", "b"))'

    def test_wrong_probe_claim_is_rejected(self):
        """The master probes answer with a bool; a wrong claim fails."""
        with pytest.raises(AssertionError):
            assert _dialect().supports_transaction_wait() is True

    def test_wrong_declaring_mixin_claim_is_rejected(self):
        """A probe declared on another mixin than its own is rejected."""
        with pytest.raises(AssertionError):
            assert "supports_truncate" in SnowflakeCapabilityMixin.__dict__

    def test_wrong_wait_drop_claim_is_rejected(self):
        """The measured defect: WAIT must not be silently dropped to BEGIN."""
        outcome = _render(lambda: BeginTransactionStatement(_dialect(), wait=True))
        with pytest.raises(AssertionError):
            assert outcome == ("rendered", "BEGIN")
