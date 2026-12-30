# src/rhosocial/activerecord/backend/impl/snowflake/suggestion/table_reshape_suggestion.py
"""Snowflake's table reshape, swap and data-copy answers.

Snowflake rebuilds a table through a shadow: create a staging table, copy the
rows into it, then make it visible under the final name.  It has no in-place
table-rewrite statement, so the default route is ``SHADOW``; a caller that
explicitly asks for ``NATIVE`` gets a refusal naming the rebuilt-table route.

Two swap forms exist and Snowflake spells both atomically:

* replacing an existing table -- ``ALTER TABLE old SWAP WITH staging`` swaps
  the two names in one transaction, and the old table is left under the
  staging name;
* making a staging table visible under a new name -- ``ALTER TABLE staging
  RENAME TO final`` is a single metadata statement.

Both answer ``atomic=True`` and a zero-width window.  A split branch and a
merged target use the second form: they have no old table at the final name to
back up.

The copy is always ``INSERT ... SELECT``.  Snowflake documents no row or
parameter ceiling, only a SQL-text budget, so the backend reports the caller's
chunk key and batch size and the ActiveRecord layer creates the batches; the
answer carries no statement for that route.  When no chunk key can be derived
the copy is refused rather than submitted as an unbounded single statement.

Constraints in Snowflake are metadata and are not enforced.  A name swap does
not update objects that reference the table, so dependents are reported as
``BLOCK`` when the request names any, and ``UNKNOWN`` when it names none --
never as ``FOLLOW``.

A satisfying answer is ``SATISFIED / VALUED`` and every reported step carries
its expression.  A refusal is ``REFUSED / ABSENT`` with a reason and a
``ChangePointFallback`` alternative; there is no ``ABSORBED`` placeholder.

Evidence: https://docs.snowflake.com/en/sql-reference/sql/alter-table
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ....expression import (
    AllColumnsWildcard,
    BaseExpression,
    Column,
    FunctionCall,
    InsertStatement,
    NamedRelationRef,
    QueryStatement,
    SelectSource,
)
from ....expression.objects import Table
from ....expression.statements import (
    AlterTableStatement,
    ColumnConstraint,
    ColumnPrimaryKeyConstraint,
    CreateTableLikeStatement,
    CreateTableStatement,
    RenameTableAction,
    TableConstraint,
    TablePrimaryKeyConstraint,
)
from ....suggestion import (
    ChangePointFallback,
    DataCopyRequest,
    DataCopyRoute,
    DataCopySuggestion,
    DependentsPolicy,
    IdentityPolicy,
    ReshapeMode,
    ReshapeProperty,
    ReshapeRoute,
    ReshapeStep,
    ReshapeStepRole,
    ReshapeStrategy,
    SuggestionAnswerStatus,
    SuggestionValueState,
    SwapStrategy,
    TableReshapeSuggestion,
    TableSwapRequest,
    TableSwapSuggestion,
    suggestion_property_reports,
)
from ..expression.statements.ddl import SnowflakeSwapTableStatement

if TYPE_CHECKING:  # pragma: no cover
    from ....suggestion import TableReshapeRequest

__all__ = ["SnowflakeTableReshapeSuggestionMixin"]


class SnowflakeTableReshapeSuggestionMixin:
    """Answer Snowflake's reshape, swap and copy decision points."""

    def suggest_table_swap(self, request: TableSwapRequest) -> TableSwapSuggestion:
        """Swap an old table with staging, or rename staging to a new name."""
        if request.table is None:
            if request.staging_name == request.final_name:
                return TableSwapSuggestion(
                    status=SuggestionAnswerStatus.REFUSED,
                    state=SuggestionValueState.ABSENT,
                    strategy=SwapStrategy.UNSUPPORTED,
                    reason=(
                        "a new-name swap needs the staging name and the final name " "to differ"
                    ),
                    alternatives=(ChangePointFallback.SUPPLY_FIELD,),
                )
            staging = Table(self, request.staging_name)
            final = Table(self, request.final_name or request.staging_name)
            statement = AlterTableStatement(
                self,
                staging,
                RenameTableAction(self, staging.name, final.name),
            )
            rollback = AlterTableStatement(
                self,
                final,
                RenameTableAction(self, final.name, staging.name),
            )
            return TableSwapSuggestion(
                status=SuggestionAnswerStatus.SATISFIED,
                state=SuggestionValueState.VALUED,
                strategy=SwapStrategy.NATIVE,
                atomic=True,
                window="0",
                steps=(ReshapeStep(ReshapeStepRole.SWAP_AFTER, statement, final.name),),
                statements=(statement,),
                rollback_statements=(rollback,),
                reason="a single rename publishes the staging table under its final name",
            )

        if not isinstance(request.table, Table):
            return TableSwapSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                strategy=SwapStrategy.UNSUPPORTED,
                reason="a replace swap needs an expression Table reference",
                alternatives=(ChangePointFallback.SUPPLY_DECLARATION,),
            )
        if request.staging_name == request.table.name:
            return TableSwapSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                strategy=SwapStrategy.UNSUPPORTED,
                reason="a replace swap needs the staging name to differ from the table name",
                alternatives=(ChangePointFallback.SUPPLY_FIELD,),
            )
        if request.final_name is not None and request.final_name != request.table.name:
            return TableSwapSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                strategy=SwapStrategy.UNSUPPORTED,
                reason=(
                    "a replace swap publishes the new data under the old table's own "
                    "name; a different final name needs the new-name form, with no old "
                    "table and no backup"
                ),
                alternatives=(ChangePointFallback.SUPPLY_FIELD,),
            )

        staging = Table(
            self,
            request.staging_name,
            catalog_name=request.table.catalog_name,
            schema_name=request.table.schema_name,
        )
        statement = SnowflakeSwapTableStatement(self, request.table, staging)
        return TableSwapSuggestion(
            status=SuggestionAnswerStatus.SATISFIED,
            state=SuggestionValueState.VALUED,
            strategy=SwapStrategy.SWAP_WITH,
            atomic=True,
            window="0",
            steps=(ReshapeStep(ReshapeStepRole.SWAP_AFTER, statement, request.table.name),),
            statements=(statement,),
            rollback_statements=(statement,),
            reason=(
                "the replaced table remains under the staging name after the swap; "
                "rename it to the requested backup name if a copy must be kept"
            ),
        )

    def suggest_data_copy(self, request: DataCopyRequest) -> DataCopySuggestion:
        """Answer ``INSERT ... SELECT``; the ActiveRecord layer creates batches."""
        if not isinstance(request.source, Table) or not isinstance(request.target, Table):
            return DataCopySuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                route=DataCopyRoute.UNSUPPORTED,
                reason="a copy needs expression Table references for source and target",
                alternatives=(ChangePointFallback.SUPPLY_DECLARATION,),
            )
        if request.online:
            return DataCopySuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                route=DataCopyRoute.UNSUPPORTED,
                reason=(
                    "Snowflake has no online copy or change-capture path; the "
                    "source must be quiesced while the rows are copied"
                ),
                alternatives=(
                    ChangePointFallback.MIGRATION,
                    ChangePointFallback.AUTHORISED_PLAN,
                ),
            )
        if request.target_partition is not None:
            return DataCopySuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                route=DataCopyRoute.UNSUPPORTED,
                reason=(
                    "Snowflake standard tables have no declarative partitioning; "
                    "use CLUSTER BY to co-locate the copied rows"
                ),
                alternatives=(ChangePointFallback.OTHER_CLAUSE,),
            )
        if request.source_filter is not None and not isinstance(
            request.source_filter, BaseExpression
        ):
            return DataCopySuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                route=DataCopyRoute.UNSUPPORTED,
                reason=(
                    "the source filter is not an expression this dialect can "
                    "render; supply it as an expression node"
                ),
                alternatives=(ChangePointFallback.SUPPLY_DECLARATION,),
            )
        if not request.chunk_key:
            return DataCopySuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                route=DataCopyRoute.UNSUPPORTED,
                reason=(
                    "an insert-select copy needs a chunk key so the batches have a "
                    "bounded range; supply column mapping keyed by that column"
                ),
                alternatives=(ChangePointFallback.SUPPLY_FIELD,),
            )

        count_source = QueryStatement(
            self,
            [FunctionCall(self, "COUNT", AllColumnsWildcard(self))],
            from_=NamedRelationRef(self, request.source),
            where=request.source_filter,
        )
        count_target = QueryStatement(
            self,
            [FunctionCall(self, "COUNT", AllColumnsWildcard(self))],
            from_=NamedRelationRef(self, request.target),
        )
        identity = IdentityPolicy.PRESERVE if request.preserve_identity else IdentityPolicy.RESET
        return DataCopySuggestion(
            status=SuggestionAnswerStatus.SATISFIED,
            state=SuggestionValueState.VALUED,
            route=DataCopyRoute.INSERT_SELECT,
            chunk_key=request.chunk_key,
            batch_limit=request.batch_size,
            order_key=request.order_key,
            identity_policy=identity,
            copy_statements=(),
            post_copy_statements=(),
            validation=(count_source, count_target),
            requires_quiesce=True,
            requires_data=True,
        )

    def suggest_table_reshape(self, request: "TableReshapeRequest") -> TableReshapeSuggestion:
        """Answer a one-to-one reshape, a split or a merge through a shadow."""
        requested = tuple(item.value for item in request.requested)
        refusal_route = (
            ReshapeRoute.SHADOW if request.mode is ReshapeMode.RESHAPE else ReshapeRoute.SPLIT_MERGE
        )

        for item in request.sources + request.targets:
            if not isinstance(item, Table):
                reason = "a table reshape needs expression Table references"
                return TableReshapeSuggestion(
                    status=SuggestionAnswerStatus.REFUSED,
                    state=SuggestionValueState.ABSENT,
                    mode=request.mode,
                    route=refusal_route,
                    reason=reason,
                    alternatives=(ChangePointFallback.SUPPLY_DECLARATION,),
                    property_reports=suggestion_property_reports(
                        requested, (), {name: reason for name in requested}
                    ),
                )
        if request.online:
            reason = (
                "Snowflake has no online table rewrite; the shadow copy reads a "
                "quiesced source, so online cannot be honoured"
            )
            return TableReshapeSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                mode=request.mode,
                route=refusal_route,
                reason=reason,
                alternatives=(
                    ChangePointFallback.MIGRATION,
                    ChangePointFallback.AUTHORISED_PLAN,
                ),
                property_reports=suggestion_property_reports(
                    requested, (), {name: reason for name in requested}
                ),
            )
        if request.target_partition is not None:
            reason = (
                "Snowflake standard tables have no declarative partitioning; "
                "use CLUSTER BY to co-locate the reshaped rows"
            )
            return TableReshapeSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                mode=request.mode,
                route=refusal_route,
                reason=reason,
                alternatives=(ChangePointFallback.OTHER_CLAUSE,),
                property_reports=suggestion_property_reports(
                    requested, (), {name: reason for name in requested}
                ),
            )
        if request.strategy is ReshapeStrategy.NATIVE:
            reason = (
                "Snowflake has no native in-place table rewrite; the shadow rebuild "
                "is the only spelling and NATIVE cannot be honoured"
            )
            return TableReshapeSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                mode=request.mode,
                route=refusal_route,
                reason=reason,
                alternatives=(
                    ChangePointFallback.REBUILD,
                    ChangePointFallback.MIGRATION,
                ),
                property_reports=suggestion_property_reports(
                    requested, (), {name: reason for name in requested}
                ),
            )
        if not request.staging_names or any(
            not isinstance(item, str) or not item.strip() for item in request.staging_names
        ):
            reason = "a shadow reshape needs a non-empty staging name for every target"
            return TableReshapeSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                mode=request.mode,
                route=refusal_route,
                reason=reason,
                alternatives=(ChangePointFallback.SUPPLY_FIELD,),
                property_reports=suggestion_property_reports(
                    requested, (), {name: reason for name in requested}
                ),
            )
        if not request.backup_names or any(
            not isinstance(item, str) or not item.strip() for item in request.backup_names
        ):
            reason = "a shadow reshape needs a non-empty backup name for every source"
            return TableReshapeSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                mode=request.mode,
                route=refusal_route,
                reason=reason,
                alternatives=(ChangePointFallback.SUPPLY_FIELD,),
                property_reports=suggestion_property_reports(
                    requested, (), {name: reason for name in requested}
                ),
            )
        if request.target_declarations and any(
            not isinstance(item, CreateTableStatement) for item in request.target_declarations
        ):
            reason = (
                "a target declaration must be a full CreateTableStatement; the "
                "staging CREATE cannot be reconstructed from any other shape"
            )
            return TableReshapeSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                mode=request.mode,
                route=refusal_route,
                reason=reason,
                alternatives=(ChangePointFallback.SUPPLY_DECLARATION,),
                property_reports=suggestion_property_reports(
                    requested, (), {name: reason for name in requested}
                ),
            )

        dependents_policy = (
            DependentsPolicy.BLOCK if request.dependents else DependentsPolicy.UNKNOWN
        )
        dependents_reason = (
            "Snowflake does not update objects that reference a renamed table and "
            "does not enforce constraints; update or recreate the named dependents "
            "explicitly"
            if request.dependents
            else ""
        )
        honoured = (
            ReshapeProperty.ROUTE.value,
            ReshapeProperty.SWAP.value,
            ReshapeProperty.COPY.value,
            ReshapeProperty.DEPENDENTS.value,
            ReshapeProperty.VALIDATION.value,
            ReshapeProperty.IDENTITY.value,
        )
        reasons = {
            ReshapeProperty.NATIVE.value: (
                "Snowflake has no native in-place table rewrite; the shadow route "
                "rebuilds through a staging table"
            )
        }

        if request.mode is ReshapeMode.RESHAPE:
            source = request.sources[0]
            target = request.targets[0]
            staging_name = request.staging_names[0]
            backup_name = request.backup_names[0]
            staging = Table(
                self,
                staging_name,
                catalog_name=target.catalog_name,
                schema_name=target.schema_name,
            )
            declaration = request.target_declarations[0] if request.target_declarations else None
            if declaration is None:
                create_statement = CreateTableLikeStatement(self, staging, source)
            else:
                create_statement = CreateTableStatement(
                    self,
                    staging,
                    list(declaration.columns),
                    indexes=list(declaration.indexes),
                    table_constraints=list(declaration.table_constraints),
                    temporary=declaration.temporary,
                    if_not_exists=declaration.if_not_exists,
                    inherits=list(declaration.inherits),
                    tablespace=declaration.tablespace,
                    storage_options=declaration.storage_options,
                    partition=declaration.partition,
                    table_options=declaration.table_options,
                )

            mapping = request.column_mappings[0] if request.column_mappings else ()
            chunk_key = ()
            if isinstance(declaration, CreateTableStatement):
                for column in declaration.columns:
                    for constraint in column.constraints:
                        if isinstance(constraint, ColumnConstraint) and isinstance(
                            constraint.branch, ColumnPrimaryKeyConstraint
                        ):
                            chunk_key = (column.name,)
                            break
                    if chunk_key:
                        break
                if not chunk_key:
                    for constraint in declaration.table_constraints:
                        if isinstance(constraint, TableConstraint) and isinstance(
                            constraint.branch, TablePrimaryKeyConstraint
                        ):
                            chunk_key = tuple(constraint.branch.columns)
                            break
            if mapping:
                if chunk_key:
                    target_to_source = {
                        target_name: source_name for source_name, target_name in mapping
                    }
                    chunk_key = tuple(target_to_source.get(name, name) for name in chunk_key)
                else:
                    chunk_key = (mapping[0][0],)
            if not chunk_key:
                reason = (
                    "a shadow reshape needs a chunk key for the batched copy; give "
                    "the target declaration a primary key or map the key column"
                )
                return TableReshapeSuggestion(
                    status=SuggestionAnswerStatus.REFUSED,
                    state=SuggestionValueState.ABSENT,
                    mode=request.mode,
                    route=refusal_route,
                    reason=reason,
                    alternatives=(ChangePointFallback.SUPPLY_FIELD,),
                    property_reports=suggestion_property_reports(
                        requested, (), {name: reason for name in requested}
                    ),
                )

            select_expressions = (
                [Column(self, source_name) for source_name, _ in mapping]
                if mapping
                else [AllColumnsWildcard(self)]
            )
            insert_columns = [target_name for _, target_name in mapping] if mapping else None
            copy_query = QueryStatement(
                self,
                select_expressions,
                from_=NamedRelationRef(self, source),
            )
            copy_statement = InsertStatement(
                self,
                staging,
                SelectSource(self, copy_query),
                columns=insert_columns,
            )
            copy = self.suggest_data_copy(
                DataCopyRequest(
                    source=source,
                    target=staging,
                    columns=mapping,
                    chunk_key=chunk_key,
                    preserve_identity=True,
                )
            )
            if copy.status is SuggestionAnswerStatus.REFUSED:
                return TableReshapeSuggestion(
                    status=SuggestionAnswerStatus.REFUSED,
                    state=SuggestionValueState.ABSENT,
                    mode=request.mode,
                    route=refusal_route,
                    reason=copy.reason,
                    alternatives=copy.alternatives,
                    property_reports=suggestion_property_reports(
                        requested, (), {name: copy.reason for name in requested}
                    ),
                )
            same_name = (
                source.name == target.name
                and source.schema_name == target.schema_name
                and source.catalog_name == target.catalog_name
            )
            if same_name:
                swap = self.suggest_table_swap(
                    TableSwapRequest(
                        staging_name=staging_name,
                        table=source,
                        backup_name=backup_name,
                    )
                )
                if swap.status is SuggestionAnswerStatus.REFUSED:
                    return TableReshapeSuggestion(
                        status=SuggestionAnswerStatus.REFUSED,
                        state=SuggestionValueState.ABSENT,
                        mode=request.mode,
                        route=refusal_route,
                        reason=swap.reason,
                        alternatives=swap.alternatives,
                        property_reports=suggestion_property_reports(
                            requested, (), {name: swap.reason for name in requested}
                        ),
                    )
            else:
                rename_statement = AlterTableStatement(
                    self,
                    staging,
                    RenameTableAction(self, staging.name, target.name),
                )
                rollback_statement = AlterTableStatement(
                    self,
                    target,
                    RenameTableAction(self, target.name, staging.name),
                )
                swap = TableSwapSuggestion(
                    status=SuggestionAnswerStatus.SATISFIED,
                    state=SuggestionValueState.VALUED,
                    strategy=SwapStrategy.NATIVE,
                    atomic=True,
                    window="0",
                    steps=(ReshapeStep(ReshapeStepRole.SWAP_AFTER, rename_statement, target.name),),
                    statements=(rename_statement,),
                    rollback_statements=(rollback_statement,),
                    reason=("a single rename publishes the staging table under its final " "name"),
                )
            backup_source = staging if same_name else source
            backup = Table(
                self,
                backup_name,
                catalog_name=backup_source.catalog_name,
                schema_name=backup_source.schema_name,
            )
            backup_statement = AlterTableStatement(
                self,
                backup_source,
                RenameTableAction(self, backup_source.name, backup.name),
            )
            steps = (
                ReshapeStep(ReshapeStepRole.CREATE_STAGING, create_statement, staging_name),
                ReshapeStep(ReshapeStepRole.COPY, copy_statement, staging_name),
                ReshapeStep(ReshapeStepRole.POST_SWAP, backup_statement, backup_name),
            )
            return TableReshapeSuggestion(
                status=SuggestionAnswerStatus.SATISFIED,
                state=SuggestionValueState.VALUED,
                mode=request.mode,
                route=ReshapeRoute.SHADOW,
                swaps=(swap,),
                copies=(copy,),
                steps=steps,
                statements=tuple(step.statement for step in steps),
                window="0",
                requires_quiesce=True,
                requires_data=True,
                dependents_policy=dependents_policy,
                reason=dependents_reason,
                property_reports=suggestion_property_reports(requested, honoured, reasons),
            )

        if request.mode is ReshapeMode.SPLIT:
            source = request.sources[0]
            swap_answers = []
            copy_answers = []
            phase_steps = []
            for index, target in enumerate(request.targets):
                staging_name = request.staging_names[index]
                staging = Table(
                    self,
                    staging_name,
                    catalog_name=target.catalog_name,
                    schema_name=target.schema_name,
                )
                declaration = (
                    request.target_declarations[index] if request.target_declarations else None
                )
                if declaration is None:
                    create_statement = CreateTableLikeStatement(self, staging, source)
                else:
                    create_statement = CreateTableStatement(
                        self,
                        staging,
                        list(declaration.columns),
                        indexes=list(declaration.indexes),
                        table_constraints=list(declaration.table_constraints),
                        temporary=declaration.temporary,
                        if_not_exists=declaration.if_not_exists,
                        inherits=list(declaration.inherits),
                        tablespace=declaration.tablespace,
                        storage_options=declaration.storage_options,
                        partition=declaration.partition,
                        table_options=declaration.table_options,
                    )
                mapping = request.column_mappings[index] if request.column_mappings else ()
                rule = request.split_rules[index] if request.split_rules else None
                if rule is not None and not isinstance(rule, BaseExpression):
                    reason = (
                        "a split rule must be an expression node; an opaque rule "
                        "cannot be rendered into the batch predicate"
                    )
                    return TableReshapeSuggestion(
                        status=SuggestionAnswerStatus.REFUSED,
                        state=SuggestionValueState.ABSENT,
                        mode=request.mode,
                        route=refusal_route,
                        reason=reason,
                        alternatives=(ChangePointFallback.SUPPLY_DECLARATION,),
                        property_reports=suggestion_property_reports(
                            requested, (), {name: reason for name in requested}
                        ),
                    )
                chunk_key = ()
                if isinstance(declaration, CreateTableStatement):
                    for column in declaration.columns:
                        for constraint in column.constraints:
                            if isinstance(constraint, ColumnConstraint) and isinstance(
                                constraint.branch, ColumnPrimaryKeyConstraint
                            ):
                                chunk_key = (column.name,)
                                break
                        if chunk_key:
                            break
                    if not chunk_key:
                        for constraint in declaration.table_constraints:
                            if isinstance(constraint, TableConstraint) and isinstance(
                                constraint.branch, TablePrimaryKeyConstraint
                            ):
                                chunk_key = tuple(constraint.branch.columns)
                                break
                if mapping:
                    if chunk_key:
                        target_to_source = {
                            target_name: source_name for source_name, target_name in mapping
                        }
                        chunk_key = tuple(target_to_source.get(name, name) for name in chunk_key)
                    else:
                        chunk_key = (mapping[0][0],)
                if not chunk_key:
                    reason = (
                        "a split copy needs a chunk key; give the target declaration "
                        "a primary key or map the key column"
                    )
                    return TableReshapeSuggestion(
                        status=SuggestionAnswerStatus.REFUSED,
                        state=SuggestionValueState.ABSENT,
                        mode=request.mode,
                        route=refusal_route,
                        reason=reason,
                        alternatives=(ChangePointFallback.SUPPLY_FIELD,),
                        property_reports=suggestion_property_reports(
                            requested, (), {name: reason for name in requested}
                        ),
                    )
                select_expressions = (
                    [Column(self, source_name) for source_name, _ in mapping]
                    if mapping
                    else [AllColumnsWildcard(self)]
                )
                insert_columns = [target_name for _, target_name in mapping] if mapping else None
                copy_query = QueryStatement(
                    self,
                    select_expressions,
                    from_=NamedRelationRef(self, source),
                    where=rule,
                )
                copy_statement = InsertStatement(
                    self,
                    staging,
                    SelectSource(self, copy_query),
                    columns=insert_columns,
                )
                copy = self.suggest_data_copy(
                    DataCopyRequest(
                        source=source,
                        target=staging,
                        columns=mapping,
                        chunk_key=chunk_key,
                        source_filter=rule,
                        preserve_identity=True,
                    )
                )
                if copy.status is SuggestionAnswerStatus.REFUSED:
                    return TableReshapeSuggestion(
                        status=SuggestionAnswerStatus.REFUSED,
                        state=SuggestionValueState.ABSENT,
                        mode=request.mode,
                        route=refusal_route,
                        reason=copy.reason,
                        alternatives=copy.alternatives,
                        property_reports=suggestion_property_reports(
                            requested, (), {name: copy.reason for name in requested}
                        ),
                    )
                rename_statement = AlterTableStatement(
                    self,
                    staging,
                    RenameTableAction(self, staging.name, target.name),
                )
                rollback_statement = AlterTableStatement(
                    self,
                    target,
                    RenameTableAction(self, target.name, staging.name),
                )
                swap = TableSwapSuggestion(
                    status=SuggestionAnswerStatus.SATISFIED,
                    state=SuggestionValueState.VALUED,
                    strategy=SwapStrategy.NATIVE,
                    atomic=True,
                    window="0",
                    steps=(ReshapeStep(ReshapeStepRole.SWAP_AFTER, rename_statement, target.name),),
                    statements=(rename_statement,),
                    rollback_statements=(rollback_statement,),
                    reason=("a single rename publishes the staging table under its final " "name"),
                )
                swap_answers.append(swap)
                copy_answers.append(copy)
                phase_steps.append(
                    ReshapeStep(ReshapeStepRole.CREATE_STAGING, create_statement, staging_name)
                )
                phase_steps.append(ReshapeStep(ReshapeStepRole.COPY, copy_statement, staging_name))

            backup_name = request.backup_names[0]
            backup = Table(
                self,
                backup_name,
                catalog_name=source.catalog_name,
                schema_name=source.schema_name,
            )
            backup_statement = AlterTableStatement(
                self,
                source,
                RenameTableAction(self, source.name, backup.name),
            )
            phase_steps.append(
                ReshapeStep(ReshapeStepRole.POST_SWAP, backup_statement, backup_name)
            )
            return TableReshapeSuggestion(
                status=SuggestionAnswerStatus.SATISFIED,
                state=SuggestionValueState.VALUED,
                mode=request.mode,
                route=ReshapeRoute.SPLIT_MERGE,
                swaps=tuple(swap_answers),
                copies=tuple(copy_answers),
                steps=tuple(phase_steps),
                statements=tuple(step.statement for step in phase_steps),
                window="one rename per target; target tables appear one at a time",
                requires_quiesce=True,
                requires_data=True,
                dependents_policy=dependents_policy,
                reason=dependents_reason,
                property_reports=suggestion_property_reports(requested, honoured, reasons),
            )

        target = request.targets[0]
        staging_name = request.staging_names[0]
        staging = Table(
            self,
            staging_name,
            catalog_name=target.catalog_name,
            schema_name=target.schema_name,
        )
        declaration = request.target_declarations[0] if request.target_declarations else None
        if declaration is None:
            create_statement = CreateTableLikeStatement(self, staging, target)
        else:
            create_statement = CreateTableStatement(
                self,
                staging,
                list(declaration.columns),
                indexes=list(declaration.indexes),
                table_constraints=list(declaration.table_constraints),
                temporary=declaration.temporary,
                if_not_exists=declaration.if_not_exists,
                inherits=list(declaration.inherits),
                tablespace=declaration.tablespace,
                storage_options=declaration.storage_options,
                partition=declaration.partition,
                table_options=declaration.table_options,
            )
        mapping = request.column_mappings[0] if request.column_mappings else ()
        chunk_key = ()
        if isinstance(declaration, CreateTableStatement):
            for column in declaration.columns:
                for constraint in column.constraints:
                    if isinstance(constraint, ColumnConstraint) and isinstance(
                        constraint.branch, ColumnPrimaryKeyConstraint
                    ):
                        chunk_key = (column.name,)
                        break
                if chunk_key:
                    break
            if not chunk_key:
                for constraint in declaration.table_constraints:
                    if isinstance(constraint, TableConstraint) and isinstance(
                        constraint.branch, TablePrimaryKeyConstraint
                    ):
                        chunk_key = tuple(constraint.branch.columns)
                        break
        if mapping:
            if chunk_key:
                target_to_source = {
                    target_name: source_name for source_name, target_name in mapping
                }
                chunk_key = tuple(target_to_source.get(name, name) for name in chunk_key)
            else:
                chunk_key = (mapping[0][0],)
        if not chunk_key:
            reason = (
                "a merge copy needs a chunk key; give the target declaration a "
                "primary key or map the key column"
            )
            return TableReshapeSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                mode=request.mode,
                route=refusal_route,
                reason=reason,
                alternatives=(ChangePointFallback.SUPPLY_FIELD,),
                property_reports=suggestion_property_reports(
                    requested, (), {name: reason for name in requested}
                ),
            )

        swap_answers = []
        copy_answers = []
        phase_steps = []
        phase_steps.append(
            ReshapeStep(ReshapeStepRole.CREATE_STAGING, create_statement, staging_name)
        )
        for index, source in enumerate(request.sources):
            rule = request.merge_rules[index] if request.merge_rules else None
            if rule is not None and not isinstance(rule, BaseExpression):
                reason = (
                    "a merge rule must be an expression node; an opaque rule "
                    "cannot be rendered into the batch predicate"
                )
                return TableReshapeSuggestion(
                    status=SuggestionAnswerStatus.REFUSED,
                    state=SuggestionValueState.ABSENT,
                    mode=request.mode,
                    route=refusal_route,
                    reason=reason,
                    alternatives=(ChangePointFallback.SUPPLY_DECLARATION,),
                    property_reports=suggestion_property_reports(
                        requested, (), {name: reason for name in requested}
                    ),
                )
            select_expressions = (
                [Column(self, source_name) for source_name, _ in mapping]
                if mapping
                else [AllColumnsWildcard(self)]
            )
            insert_columns = [target_name for _, target_name in mapping] if mapping else None
            copy_query = QueryStatement(
                self,
                select_expressions,
                from_=NamedRelationRef(self, source),
                where=rule,
            )
            copy_statement = InsertStatement(
                self,
                staging,
                SelectSource(self, copy_query),
                columns=insert_columns,
            )
            copy = self.suggest_data_copy(
                DataCopyRequest(
                    source=source,
                    target=staging,
                    columns=mapping,
                    chunk_key=chunk_key,
                    source_filter=rule,
                    preserve_identity=True,
                )
            )
            if copy.status is SuggestionAnswerStatus.REFUSED:
                return TableReshapeSuggestion(
                    status=SuggestionAnswerStatus.REFUSED,
                    state=SuggestionValueState.ABSENT,
                    mode=request.mode,
                    route=refusal_route,
                    reason=copy.reason,
                    alternatives=copy.alternatives,
                    property_reports=suggestion_property_reports(
                        requested, (), {name: copy.reason for name in requested}
                    ),
                )
            copy_answers.append(copy)
            phase_steps.append(ReshapeStep(ReshapeStepRole.COPY, copy_statement, staging_name))

        rename_statement = AlterTableStatement(
            self,
            staging,
            RenameTableAction(self, staging.name, target.name),
        )
        rollback_statement = AlterTableStatement(
            self,
            target,
            RenameTableAction(self, target.name, staging.name),
        )
        swap = TableSwapSuggestion(
            status=SuggestionAnswerStatus.SATISFIED,
            state=SuggestionValueState.VALUED,
            strategy=SwapStrategy.NATIVE,
            atomic=True,
            window="0",
            steps=(ReshapeStep(ReshapeStepRole.SWAP_AFTER, rename_statement, target.name),),
            statements=(rename_statement,),
            rollback_statements=(rollback_statement,),
            reason="a single rename publishes the staging table under its final name",
        )
        swap_answers.append(swap)
        for index, source in enumerate(request.sources):
            backup_name = request.backup_names[index]
            backup = Table(
                self,
                backup_name,
                catalog_name=source.catalog_name,
                schema_name=source.schema_name,
            )
            backup_statement = AlterTableStatement(
                self,
                source,
                RenameTableAction(self, source.name, backup.name),
            )
            phase_steps.append(
                ReshapeStep(ReshapeStepRole.POST_SWAP, backup_statement, backup_name)
            )
        return TableReshapeSuggestion(
            status=SuggestionAnswerStatus.SATISFIED,
            state=SuggestionValueState.VALUED,
            mode=request.mode,
            route=ReshapeRoute.SPLIT_MERGE,
            swaps=tuple(swap_answers),
            copies=tuple(copy_answers),
            steps=tuple(phase_steps),
            statements=tuple(step.statement for step in phase_steps),
            window="one rename after all copies; the merged target appears atomically",
            requires_quiesce=True,
            requires_data=True,
            dependents_policy=dependents_policy,
            reason=dependents_reason,
            property_reports=suggestion_property_reports(requested, honoured, reasons),
        )
