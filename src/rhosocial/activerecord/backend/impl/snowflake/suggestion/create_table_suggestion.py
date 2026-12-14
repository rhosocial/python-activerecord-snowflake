# src/rhosocial/activerecord/backend/impl/snowflake/suggestion/create_table_suggestion.py
"""Snowflake's CREATE TABLE declaration suggestion.

A standard Snowflake table carries its columns, its constraints (always
``NOT ENFORCED`` except ``NOT NULL``) and an inline ``COMMENT`` in one
``CREATE TABLE``; it has no secondary indexes and no declarative partitioning
(``CLUSTER BY`` clusters micro-partitions, it does not create addressable
partitions).  A generated key is either an ``IDENTITY`` column or a separate
sequence object, so a named sequence plan is ordered before the table.

DDL autocommits on Snowflake.  A multi-step chain is still returned in full --
the non-transactional advisory only says it cannot be rolled back.
"""

from __future__ import annotations

from ....expression.objects import Table
from ....suggestion import (
    ChangePointFallback,
    ConstraintKind,
    CreateTableRequest,
    CreateTableSuggestion,
    PartitionProperty,
    SuggestionAnswerStatus,
    SuggestionValueState,
    TableStepRole,
    chain_advisories,
    comment_statements,
    constraint_step_statements,
    create_table_steps,
    dialect_transactional_ddl,
    failure_policy,
    generated_key_object,
    has_plan_facts,
    partition_property_reports,
    supplied_properties,
)
from ....suggestion.protocols import GeneratedKeySuggestionSupport

__all__ = ["SnowflakeCreateTableSuggestionMixin"]


class SnowflakeCreateTableSuggestionMixin:
    """Absorb a table declaration into Snowflake's CREATE TABLE plan."""

    #: Snowflake accepts ``ALTER TABLE ... ADD CONSTRAINT`` for a foreign
    #: key, but constraints are metadata (``NOT ENFORCED``); the single
    #: CREATE TABLE statement carries them, so no post-table step is planned.
    defers_foreign_keys = False

    def suggest_create_table(self, request: CreateTableRequest) -> CreateTableSuggestion:
        table = request.table
        supported = isinstance(table, Table) and self.supports_create_table()
        if not isinstance(table, Table):
            refusal_alternatives = (ChangePointFallback.SUPPLY_DECLARATION,)
            refusal_reason = "CREATE TABLE needs an expression Table reference"
        elif not supported:
            refusal_alternatives = (ChangePointFallback.MIGRATION,)
            refusal_reason = "Snowflake does not support CREATE TABLE"
        else:
            refusal_alternatives = ()
            refusal_reason = ""
        partition_names = {str(item) for item in PartitionProperty}
        honoured = (
            (PartitionProperty.TABLE,) if isinstance(table, Table) else ()
        ) + supplied_properties(request)
        if not self.supports_partitioned_table_creation():
            honoured = tuple(item for item in honoured if str(item) != "partition")
        if not self.supports_create_index():
            honoured = tuple(item for item in honoured if str(item) != "indexes")
        reasons = {}
        for name in request.requested:
            text = str(name)
            if text in partition_names:
                reasons[name] = "CREATE TABLE needs an expression Table reference"
            elif text == "partition":
                reasons[name] = (
                    "Snowflake standard tables have no declarative partitioning; "
                    "CLUSTER BY clusters micro-partitions, it is not a partition "
                    "declaration"
                )
            elif text == "indexes":
                reasons[name] = "Snowflake standard tables have no secondary indexes"
            else:
                reasons[name] = "the requested CREATE TABLE property was not supplied"
        reports = partition_property_reports(request.requested, honoured, reasons)
        transactional = dialect_transactional_ddl(self)
        steps = ()
        layout = None
        generated_key = None
        if supported and has_plan_facts(request):
            layout = self.suggest_create_table_layout()
            generated_key_request = request.generated_key
            if generated_key_request is not None and isinstance(
                self, GeneratedKeySuggestionSupport
            ):
                generated_key = self.suggest_generated_key(generated_key_request)
            comments = request.comments
            constraints = request.constraints
            foreign_keys = tuple(
                constraint
                for constraint in constraints
                if constraint.kind is ConstraintKind.FOREIGN_KEY
            )
            steps = create_table_steps(
                inline_index=layout.inline_index,
                inline_comment=layout.inline_comment,
                # Standard Snowflake tables have no secondary indexes, so an
                # index shape never becomes a step.
                index_count=0,
                comment_count=((1 if comments.table else 0) + len(comments.columns)),
                foreign_key_count=(len(foreign_keys) if self.defers_foreign_keys else 0),
                generated_key_object=generated_key_object(self, generated_key),
                index_statements=(),
                comment_statements=comment_statements(self, table, comments),
                foreign_key_statements=(
                    constraint_step_statements(self, table, foreign_keys)
                    if self.defers_foreign_keys
                    else ()
                ),
            )
        step_count = len(steps) if steps else 1
        single_table_step = len(steps) == 1 and steps[0].role is TableStepRole.TABLE
        return CreateTableSuggestion(
            status=(
                SuggestionAnswerStatus.SATISFIED if supported else SuggestionAnswerStatus.REFUSED
            ),
            state=SuggestionValueState.ABSORBED if supported else SuggestionValueState.ABSENT,
            inline=supported and (not steps or single_table_step),
            transactional_ddl=transactional,
            property_reports=reports,
            steps=steps,
            failure_policy=failure_policy(transactional, step_count),
            advisories=chain_advisories(transactional, step_count),
            layout=layout,
            generated_key=generated_key,
            partition=request.partition,
            alternatives=refusal_alternatives,
            reason=refusal_reason,
        )
