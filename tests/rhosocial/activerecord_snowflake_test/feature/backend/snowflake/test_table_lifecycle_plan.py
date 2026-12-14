# tests/rhosocial/activerecord_snowflake_test/feature/backend/snowflake/test_table_lifecycle_plan.py
"""Snowflake's CREATE TABLE / DROP TABLE plans: roles, order, advisories.

Offline only: the dialect is built directly and no connection is opened.
"""

from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.expression.types import IntegerType
from rhosocial.activerecord.backend.impl.snowflake.dialect import SnowflakeDialect
from rhosocial.activerecord.backend.suggestion import (
    CommentShape,
    CreateTableProperty,
    CreateTableRequest,
    DropTableProperty,
    DropTableRequest,
    FailurePolicy,
    GeneratedKeyAction,
    GeneratedKeyOrigin,
    GeneratedKeyPreference,
    GeneratedKeyRequest,
    GeneratedKeySequencePlan,
    GeneratedKeySuggestion,
    GeneratedMechanism,
    IndexShape,
    SequenceDisposition,
    TableAdvisory,
    TableStepRole,
)


class _NamedSequenceDialect(SnowflakeDialect):
    """A Snowflake variant whose generated key names its sequence object."""

    def suggest_generated_key(self, request) -> GeneratedKeySuggestion:
        return GeneratedKeySuggestion.valued(
            mechanism=GeneratedMechanism.SEQUENCE,
            origin=GeneratedKeyOrigin.NATIVE,
            action=GeneratedKeyAction.NO_ACTION,
            storage_type=request.default_type,
            sequence=GeneratedKeySequencePlan(create=True, name="events_id_seq"),
        )


def _dialect():
    return SnowflakeDialect(version=(8, 0, 0))


def _table(dialect):
    return Table(dialect, "events")


def _generated_key_request():
    return GeneratedKeyRequest(default_type=IntegerType())


class TestCreatePlan:
    def test_plain_request_keeps_the_historical_answer(self):
        dialect = _dialect()
        answer = dialect.suggest_create_table(CreateTableRequest(table=_table(dialect)))
        assert answer.state.value == "absorbed"
        assert answer.inline is True
        assert answer.steps == ()
        assert answer.statements == ()

    def test_table_comment_is_inline_and_adds_no_step(self):
        dialect = _dialect()
        answer = dialect.suggest_create_table(
            CreateTableRequest(
                table=_table(dialect),
                comments=CommentShape(table=True, table_text="events"),
            )
        )
        assert answer.layout.inline_comment is True
        assert answer.step_roles == (TableStepRole.TABLE,)
        assert answer.inline is True

    def test_index_shape_is_reported_but_never_planned(self):
        dialect = _dialect()
        answer = dialect.suggest_create_table(
            CreateTableRequest(
                table=_table(dialect),
                indexes=(IndexShape(name="ix_events_id", columns=("id",)),),
                requested=(CreateTableProperty.INDEXES,),
            )
        )
        assert TableStepRole.INDEX not in answer.step_roles
        report = answer.property_reports[0]
        assert report.honoured is False
        assert "no secondary indexes" in report.reason

    def test_no_partition_child_is_ever_planned(self):
        dialect = _dialect()
        answer = dialect.suggest_create_table(
            CreateTableRequest(
                table=_table(dialect),
                partition=object(),
                requested=(CreateTableProperty.PARTITION,),
            )
        )
        assert TableStepRole.PARTITION_CHILD not in answer.step_roles
        report = answer.property_reports[0]
        assert report.honoured is False
        assert "no declarative partitioning" in report.reason

    def test_identity_key_needs_no_prelude(self):
        dialect = _dialect()
        answer = dialect.suggest_create_table(
            CreateTableRequest(table=_table(dialect), generated_key=_generated_key_request())
        )
        assert answer.generated_key.mechanism is GeneratedMechanism.IDENTITY
        assert answer.step_roles == (TableStepRole.TABLE,)

    def test_unnamed_sequence_plan_invents_no_step(self):
        dialect = _dialect()
        answer = dialect.suggest_create_table(
            CreateTableRequest(
                table=_table(dialect),
                generated_key=GeneratedKeyRequest(
                    default_type=IntegerType(),
                    preference=GeneratedKeyPreference.SEQUENCE,
                ),
            )
        )
        assert answer.generated_key.mechanism is GeneratedMechanism.SEQUENCE
        # A sequence plan without a name cannot be materialised.
        assert answer.step_roles == (TableStepRole.TABLE,)

    def test_named_sequence_step_comes_first(self):
        dialect = _NamedSequenceDialect(version=(8, 0, 0))
        answer = dialect.suggest_create_table(
            CreateTableRequest(table=_table(dialect), generated_key=_generated_key_request())
        )
        assert answer.step_roles[0] is TableStepRole.GENERATED_KEY_OBJECT
        assert answer.step_roles[1] is TableStepRole.TABLE
        assert answer.steps[0].statement is not None


class TestDropPlan:
    def test_plain_request_keeps_the_historical_answer(self):
        dialect = _dialect()
        answer = dialect.suggest_drop_table(DropTableRequest(table=_table(dialect)))
        assert answer.state.value == "valued"
        assert answer.inline is True
        assert answer.steps == ()
        assert len(answer.statements) == 1

    def test_drop_is_the_reverse_of_create(self):
        dialect = _dialect()
        answer = dialect.suggest_drop_table(
            DropTableRequest(
                table=_table(dialect),
                inbound_foreign_keys=("order_items.order_id",),
                external_sequences=("events_audit_seq",),
            )
        )
        assert answer.step_roles == (
            TableStepRole.DEPENDENT_CONSTRAINT,
            TableStepRole.TABLE,
            TableStepRole.SEQUENCE,
        )
        assert answer.steps[0].target == "order_items.order_id"
        assert answer.steps[-1].target == "events_audit_seq"
        assert answer.inline is False

    def test_owned_sequence_is_kept_and_external_is_left_to_its_owner(self):
        dialect = _dialect()
        answer = dialect.suggest_drop_table(
            DropTableRequest(
                table=_table(dialect),
                owned_sequences=("events_id_seq",),
                external_sequences=("events_audit_seq",),
            )
        )
        assert answer.sequence_dispositions == (
            ("events_id_seq", SequenceDisposition.KEPT),
            ("events_audit_seq", SequenceDisposition.EXTERNAL_OWNER),
        )

    def test_owned_sequence_alone_does_not_change_the_plan(self):
        dialect = _dialect()
        answer = dialect.suggest_drop_table(
            DropTableRequest(table=_table(dialect), owned_sequences=("events_id_seq",))
        )
        assert answer.steps == ()
        assert answer.inline is True
        assert answer.sequence_dispositions == (("events_id_seq", SequenceDisposition.KEPT),)

    def test_partition_flag_is_reported_as_not_honoured(self):
        dialect = _dialect()
        answer = dialect.suggest_drop_table(
            DropTableRequest(
                table=_table(dialect),
                partitioned=True,
                requested=(DropTableProperty.PARTITION,),
            )
        )
        assert answer.property_reports[0].honoured is False


class TestAdvisory:
    def test_autocommit_chain_still_runs_and_warns(self):
        dialect = _dialect()
        answer = dialect.suggest_drop_table(
            DropTableRequest(
                table=_table(dialect),
                inbound_foreign_keys=("order_items.order_id",),
                external_sequences=("events_audit_seq",),
            )
        )
        assert answer.status.value == "satisfied"
        assert answer.state.value == "valued"
        assert answer.transactional_ddl is False
        assert answer.failure_policy is FailurePolicy.STOP_AND_REPORT
        assert TableAdvisory.NON_TRANSACTIONAL_CHAIN in answer.advisories
        assert TableAdvisory.EXTERNAL_INTERFERENCE in answer.advisories
        assert TableAdvisory.NO_SUCCESS_GUARANTEE in answer.advisories
        # The chain is still executable.
        assert answer.statements

    def test_single_statement_has_no_advisory(self):
        dialect = _dialect()
        answer = dialect.suggest_drop_table(DropTableRequest(table=_table(dialect)))
        assert answer.failure_policy is FailurePolicy.SINGLE_STATEMENT
        assert answer.advisories == ()
