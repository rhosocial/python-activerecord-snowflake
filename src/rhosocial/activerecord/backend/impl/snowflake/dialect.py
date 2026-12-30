"""Snowflake backend SQL dialect implementation.

This dialect implements protocols for features that Snowflake actually supports,
based on the Snowflake version provided at initialization.

Snowflake SQL is largely ANSI SQL compliant with extensions for:
- VARIANT/ARRAY/OBJECT semi-structured data types
- Time travel queries (AT/BEFORE)
- CLONE operations
- Stage-based data loading (COPY INTO)
- MERGE with complex conditions
- Warehouse-based compute management
"""
from typing import Any, Tuple, TYPE_CHECKING

if TYPE_CHECKING:
    from .expression.value_types.identifier import SnowflakeIdentifierExpression

from rhosocial.activerecord.backend.dialect.base import SQLDialectBase
from rhosocial.activerecord.backend.dialect.mixins import (

    ArrayMixin,
    AutoIncrementColumnMixin,
    CollationMixin,
    ColumnAttributeMixin,
    LpadMixin,
    RepeatMixin,
    RpadMixin,
    CommentMixin,
    ConstraintMixin,
    CTEMixin,
    DDLColumnMixin,
    DateTimeMixin,
    DMLMixin,
    DQLMixin,
    # The object tree: one ``format_<kind>_object`` per kind, each rendering
    # through ``NamespaceMixin`` for the namespace levels. Snowflake overrides
    # none of them; ``db.schema.table`` falls out of the slots they are handed.
    DatabaseNameMixin,
    IndexObjectMixin,
    MaterializedViewObjectMixin,
    NamespaceMixin,
    RelationSourceMixin,
    SchemaNameMixin,
    SequenceObjectMixin,
    TableObjectMixin,
    TypeObjectMixin,
    ViewObjectMixin,
    ExplainMixin,
    ExpressionMixin,
    IdentityColumnMixin,
    ILIKEMixin,
    IndexMixin,
    IntrospectionMixin,
    JoinMixin,
    JSONMixin,
    LateralJoinMixin,
    MergeMixin,
    PredicateMixin,
    SchemaMixin,
    SequenceMixin,
    SetOperationMixin,
    TableMixin,
    TransactionControlMixin,
    TruncateMixin,
    UpsertMixin,
    ViewMixin,
    WindowFunctionMixin,
)

from .reserved_words import SNOWFLAKE_RESERVED_WORDS
from .mixins import (
    SnowflakeArrayMixin,
    SnowflakeCloneMixin,
    SnowflakeNamespaceMixin,
    SnowflakeDMLMixin,
    SnowflakeFileFormatMixin,
    SnowflakeIntrospectionMixin,
    SnowflakeMaterializedViewMixin,
    SnowflakePartitionMixin,
    SnowflakePipeMixin,
    SnowflakePivotMixin,
    SnowflakeRoutineMixin,
    SnowflakeSampleMixin,
    SnowflakeShowMixin,
    SnowflakeStageMixin,
    SnowflakeStreamMixin,
    SnowflakeTableModifierMixin,
    SnowflakePolicyTagMixin,
    SnowflakeTaskMixin,
    SnowflakeTimeTravelMixin,
    SnowflakeTransactionMixin,
    SnowflakeTypeDDLMixin,
    SnowflakeDataTypeSuggestionsMixin,
    SnowflakeTypeSupportMixin,
    # Database-assigned integer columns: core's generic mixin for this domain is
    # not a base of this dialect, so the answer is this backend's own; its
    # stable group id is snowflake:database_assigned_integer_column.
    SnowflakeDatabaseAssignedColumnMixin,
    # Column types: which column class each common Python type means on this
    # server. Core's ColumnTypeMixin was removed in the suggestion refactor, so
    # this mixin is standalone and answers ColumnTypeSuggestionSupport itself.
    # Placed among the Snowflake-specific mixins because nothing generic can
    # answer for a VARIANT document or for Snowflake's ILIKE.
    SnowflakeColumnTypeMixin,
    SnowflakeUndropMixin,
    SnowflakeVariantMixin,
    SnowflakeAlterColumnModifierMixin,
    SnowflakeIndexMixin,
    SnowflakeWarehouseMixin,
    SnowflakeSchemaMixin,
    SnowflakeDatabaseMixin,
    SnowflakeSequenceMixin,
    # New mixins from dialect.py split
    SnowflakeDateTimeMixin,
    SnowflakeCollationMixin,
    SnowflakeSetOperationMixin,
    SnowflakeLateralJoinMixin,
    SnowflakeDQLMixin,
    SnowflakeCapabilityMixin,
    SnowflakeConstraintMixin,
    SnowflakeILIKEMixin,
    SnowflakeTrimMixin,
    SnowflakeGeneratedColumnMixin,
    SnowflakeOrderedSetAggregationMixin,
    SnowflakeTruncateMixin,
    SnowflakeWildcardMixin,
    SnowflakeLiteralValueMixin,
    SnowflakeMergeMixin,
)

from .suggestion import (
    SnowflakeBatchLimitsSuggestionMixin,
    SnowflakeColumnReorderSuggestionMixin,
    SnowflakeCreateTableLayoutSuggestionMixin,
    SnowflakeCreateTableSuggestionMixin,
    SnowflakeAlterColumnSuggestionMixin,
    SnowflakeAlterCommentSuggestionMixin,
    SnowflakeAlterConstraintSuggestionMixin,
    SnowflakeAlterSequenceSuggestionMixin,
    SnowflakeAlterTableLevelSuggestionMixin,
    SnowflakeDMLReturningSuggestionMixin,
    SnowflakeDropTableSuggestionMixin,
    SnowflakeGeneratedKeySuggestionMixin,
    SnowflakePartitionAddSuggestionMixin,
    SnowflakePartitionBuildSuggestionMixin,
    SnowflakePartitionDropSuggestionMixin,
    SnowflakePartitionMergeSuggestionMixin,
    SnowflakePartitionRemovePartitioningSuggestionMixin,
    SnowflakePartitionRetentionSuggestionMixin,
    SnowflakePartitionSchemeChangeSuggestionMixin,
    SnowflakePartitionSplitSuggestionMixin,
    SnowflakePartitionTableDropSuggestionMixin,
    SnowflakeStringConcatenationSuggestionMixin,
    SnowflakeTableConstraintChangeSuggestionMixin,
    SnowflakeTableIndexChangeSuggestionMixin,
    SnowflakeTableReshapeSuggestionMixin,
    SnowflakeUpsertSuggestionMixin,
)


class SnowflakeDialect(
    # Backend suggestion first: no core mixin may shadow its answer. This is
    # the INSERT-return policy: Snowflake has no DML RETURNING, so the answer
    # is a same-transaction follow-up read when a key exists, or no return.
    SnowflakeDMLReturningSuggestionMixin,
    # The layout answer is assembled from this dialect's own capability probes
    # below.
    SnowflakeCreateTableLayoutSuggestionMixin,
    SnowflakeGeneratedKeySuggestionMixin,
    # The INSERT-conflict policy: Snowflake has no ON CONFLICT clause, so the
    # upsert intent is refused and routed to a separate MERGE statement.
    SnowflakeUpsertSuggestionMixin,
    # How many rows one statement may carry. Snowflake documents a statement
    # size, not a parameter count, so this answer is all-``None``; it is still
    # listed because a caller must be able to ask the question.
    SnowflakeBatchLimitsSuggestionMixin,
    # The four multi-step change points. No column-position action exists;
    # constraint ADD is possible from the enriched declarations, and a drop can
    # now be addressed by kind from the same declarations (CHECK by name); index
    # DDL is hybrid-only and unmodelled; and there is no addressable partition
    # DDL. Each answer carries its own evidence.
    SnowflakeColumnReorderSuggestionMixin,
    SnowflakeTableConstraintChangeSuggestionMixin,
    SnowflakeTableIndexChangeSuggestionMixin,
    SnowflakePartitionSchemeChangeSuggestionMixin,
    # Snowflake has no declarative partitioning; these answer the partition
    # suggestion protocols with an explicit refusal (or, for the whole-table
    # drop, the ordinary DROP TABLE answer).
    SnowflakePartitionBuildSuggestionMixin,
    SnowflakePartitionAddSuggestionMixin,
    SnowflakePartitionDropSuggestionMixin,
    SnowflakePartitionRetentionSuggestionMixin,
    SnowflakePartitionTableDropSuggestionMixin,
    SnowflakePartitionRemovePartitioningSuggestionMixin,
    SnowflakePartitionSplitSuggestionMixin,
    SnowflakePartitionMergeSuggestionMixin,
    SnowflakeCreateTableSuggestionMixin,
    # One operation, one protocol: each ALTER intent is answered on its own
    # (a native statement, a composed drop+add, or an explicit refusal).
    SnowflakeAlterColumnSuggestionMixin,
    SnowflakeAlterConstraintSuggestionMixin,
    SnowflakeAlterCommentSuggestionMixin,
    SnowflakeAlterSequenceSuggestionMixin,
    SnowflakeAlterTableLevelSuggestionMixin,
    SnowflakeDropTableSuggestionMixin,
    # Reshape, swap and data copy: Snowflake rebuilds through a shadow table
    # and publishes it with SWAP WITH (replace) or RENAME TO (new name).
    SnowflakeTableReshapeSuggestionMixin,
    # Core's concatenation formatter asks the dialect for its spelling; this
    # answer must precede core's ExpressionMixin (below).
    SnowflakeStringConcatenationSuggestionMixin,
    # The bases below come in bundles: a backend mixin, then the core bundle
    # it stands in for. The backend's answer has to come first -- a mixin
    # placed after the class it overrides never wins -- so a new mixin goes
    # immediately before the core mixin it overrides, and the pairing is read
    # off the list. Two positions sit outside that pairing and are called out
    # where they occur: a mixin that overrides a method ``SQLDialectBase``
    # defines has to precede the base, and a mixin that subclasses a core
    # mixin has to precede it too (C3: a subclass precedes its base).
    # Plain index DDL: Snowflake has none for ordinary tables. Every index
    # probe answers False and both statement formatters refuse by name; the
    # hybrid-table index family is a different table kind and is not modelled.
    # Before SQLDialectBase so core's CreateIndexMixin / DropIndexMixin /
    # CreateTableMixin answers cannot win (the core mixins are inherited
    # through that base, so their MRO slots land before a later direct base).
    SnowflakeIndexMixin,
    # Ahead of ``SQLDialectBase``, unlike every other mixin here. Those add
    # methods the base does not have, so their position is a readability
    # choice; this one overrides ``format_literal``, and a mixin placed after
    # the class it overrides never wins. It resolves Snowflake's two tier-2
    # spellings -- binary and UUID -- and leaves the base's portable forms and
    # the literal-construction protocol to it. INTERVAL has no branch there on
    # purpose, so the base's explicit failure is the answer.
    SnowflakeLiteralValueMixin,
    SQLDialectBase,
    RelationSourceMixin,
    # The whole naming side, stated once: which namespace levels a name may
    # carry, and the rule that a database is never usable without a schema.
    # Placed before every ``*NameMixin`` below and before NamespaceMixin, so it
    # overrides the shared defaults; each ``*NameMixin`` in turn precedes
    # NamespaceMixin so its own ``format_*_object`` wins over the inherited one.
    SnowflakeNamespaceMixin,
    # The object tree. Each ``*NameMixin`` renders one object kind. The
    # ``*Support`` protocols name those ``format_*_object`` methods; they are
    # satisfied structurally by the methods these mixins define, so no protocol
    # class is listed as a base.
    # The object kinds Snowflake's own statements hold. Trigger, routine,
    # foreign-table, synonym, domain and property-graph objects are left out on
    # purpose: the engine either has none of them, or exposes them through a
    # statement of its own that carries a bare name. Naming one is not a
    # capability to claim where no statement asks for it.
    TableObjectMixin,
    ViewObjectMixin,
    MaterializedViewObjectMixin,
    IndexObjectMixin,
    SequenceObjectMixin,
    TypeObjectMixin,
    SchemaNameMixin,
    DatabaseNameMixin,
    NamespaceMixin,
    # New Snowflake-specific mixins (BEFORE generic mixins they override)
    SnowflakeDateTimeMixin,
    SnowflakeCollationMixin,
    SnowflakeSetOperationMixin,
    SnowflakeLateralJoinMixin,
    SnowflakeDQLMixin,
    SnowflakeCapabilityMixin,
    # Constraint capabilities: every answer core's constraint probes and
    # renderers consult, declared in this package. Placed well before the core
    # ``ConstraintMixin`` / ``DDLColumnMixin`` (below) so the local answers win
    # over the shared defaults.
    SnowflakeConstraintMixin,
    SnowflakeILIKEMixin,
    SnowflakeGeneratedColumnMixin,
    SnowflakeOrderedSetAggregationMixin,
    # The wildcard split: core gives each asterisk position its own formatter,
    # and Snowflake spells both of them with an optional filter. Placed before
    # the core ``ExpressionMixin`` (below) so its overrides win.
    SnowflakeWildcardMixin,
    # TRIM/LPAD/RPAD/REPEAT are nodes with default formatters. LPAD, RPAD and
    # REPEAT are the shared spellings verbatim on Snowflake, so the generic
    # mixins are the answer for those three; TRIM differs and is overridden by
    # SnowflakeTrimMixin (above) for the reason documented there.
    SnowflakeTrimMixin,
    LpadMixin,
    RepeatMixin,
    RpadMixin,
    SnowflakeTruncateMixin,
    SnowflakeColumnTypeMixin,
    # New Mixins (shared by all modern backends)
    PredicateMixin,
    ILIKEMixin,
    ExpressionMixin,
    DateTimeMixin,
    DQLMixin,
    SnowflakeDMLMixin,  # Before DMLMixin to override INSERT OVERWRITE rendering
    DMLMixin,
    SnowflakeAlterColumnModifierMixin,  # Before DDLColumnMixin to override format_*_action
    DDLColumnMixin,
    # Column-attribute dispatch moved out of DDLColumnMixin into its own mixin;
    # SnowflakeCollationMixin (above) overrides its quoted-COLLATE spelling.
    ColumnAttributeMixin,
    AutoIncrementColumnMixin,
    IdentityColumnMixin,
    # Database-assigned integer columns: core's generic mixin for this domain is
    # not a base of this dialect, so the answer is this backend's own, with the
    # stable group id snowflake:database_assigned_integer_column.
    SnowflakeDatabaseAssignedColumnMixin,
    SnowflakeTypeDDLMixin,
    # Suggested data types: the DDL half of the type answer. Ahead of
    # SnowflakeTypeSupportMixin, which inherits core's
    # NotImplementedError-raising default, so this dialect's answers win.
    SnowflakeDataTypeSuggestionsMixin,
    SnowflakeTypeSupportMixin,
    SetOperationMixin,
    # Deliberate: Snowflake's own sequence grammar, placed immediately before
    # the core ``SequenceMixin`` so its three formatters win. Core's emits
    # MINVALUE / MAXVALUE / CYCLE / CACHE / NO ORDER / OWNED BY, all of which
    # Snowflake rejects; the probes in SnowflakeCapabilityMixin (above) declare
    # which options this dialect does accept.
    SnowflakeSequenceMixin,
    SequenceMixin,
    # Standard SQL mixins
    CollationMixin,
    CTEMixin,

    WindowFunctionMixin,
    JSONMixin,

    SnowflakeArrayMixin,  # Before ArrayMixin
    ArrayMixin,
    ExplainMixin,
    SnowflakeMergeMixin,  # Before MergeMixin to enable its own MERGE probe
    MergeMixin,

    UpsertMixin,
    LateralJoinMixin,
    JoinMixin,
    SnowflakeMaterializedViewMixin,  # Before ViewMixin to override materialized view rendering
    ViewMixin,
    TruncateMixin,
    SnowflakeSchemaMixin,  # Before SchemaMixin to enable Snowflake schema DDL
    SnowflakeDatabaseMixin,
    SchemaMixin,
    IndexMixin,
    SnowflakeTableModifierMixin,  # Before TableMixin to override create-table capability flags
    SnowflakePolicyTagMixin,
    TableMixin,
    ConstraintMixin,
    CommentMixin,
    # Snowflake-specific mixins (before generic IntrospectionMixin to override methods)
    SnowflakeTransactionMixin,
    # Core's TransactionControlMixin supplies the transaction formatters and
    # default probes. It must come *after* SnowflakeTransactionMixin so the
    # backend's own supports_* answers win instead of being dead code.
    TransactionControlMixin,
    SnowflakeTimeTravelMixin,
    SnowflakeVariantMixin,
    SnowflakeCloneMixin,
    SnowflakeStageMixin,
    SnowflakeWarehouseMixin,
    SnowflakeStreamMixin,
    SnowflakeTaskMixin,
    SnowflakePipeMixin,
    SnowflakeFileFormatMixin,
    SnowflakeRoutineMixin,
    SnowflakeUndropMixin,
    SnowflakePartitionMixin,
    SnowflakeSampleMixin,
    SnowflakePivotMixin,
    SnowflakeShowMixin,
    SnowflakeIntrospectionMixin,  # Must be before IntrospectionMixin
    IntrospectionMixin,
    # No ``*Support`` protocol is a base here: each is ``runtime_checkable`` and
    # satisfied structurally by the methods the mixins above define. Inheriting
    # one would only add its ellipsis stubs -- attributes that make
    # ``isinstance`` answer True for a method this dialect never implemented,
    # which is the lie the conformance suite exists to catch.
):
    """Snowflake SQL dialect implementation.

    Snowflake supports most ANSI SQL features plus:
    - CTEs (including recursive)
    - Window functions
    - MERGE with complex conditions
    - QUALIFY clause for window function filtering
    - JSON/VARIANT semi-structured data
    - Time travel queries
    - CLONE operations

    Version is represented as (major, minor, patch) and used for
    feature gating where applicable.
    """
    # Container: a statement / type aggregation, not one capability question.
    __capability_kind__ = "container"

    def __init__(
        self,
        version: Tuple[int, ...] = (8, 0, 0),
        **kwargs: Any,
    ) -> None:
        """Initialize Snowflake dialect with version.

        Args:
            version: Snowflake server version as (major, minor, patch) tuple.
        """
        super().__init__(**kwargs)
        self._reserved_words = SNOWFLAKE_RESERVED_WORDS
        self.version = version

    def get_parameter_placeholder(self, index: int = 0) -> str:
        """Get the parameter placeholder for Snowflake.

        Snowflake uses pyformat style (%s) with snowflake-connector-python.
        """
        return "%s"

    def supports_dynamic_identifier(self) -> bool:
        """Snowflake supports IDENTIFIER() dynamic binding."""
        return True

    def _render_dynamic_identifier(self, expr: str) -> str:
        """Format an IDENTIFIER(placeholder) dynamic object reference."""
        placeholder = self.get_parameter_placeholder()
        return f"IDENTIFIER({placeholder})"

    def format_dynamic_identifier_expression(
        self, expr: "SnowflakeIdentifierExpression"
    ) -> Tuple[str, tuple]:
        """Format an ``IDENTIFIER(placeholder)`` dynamic identifier node.

        The object name is handed back as a bind parameter rather than
        interpolated into the SQL, so no caller can smuggle an identifier
        through string concatenation.

        Args:
            expr: :class:`SnowflakeIdentifierExpression`.

        Returns:
            Tuple of (SQL string, identifier parameter tuple).
        """
        sql = self._render_dynamic_identifier(expr.identifier)
        return sql, (expr.identifier,)

    # ========== Snowflake-Specific SQL Formatting ==========

    # Time travel, VARIANT, ARRAY, CLONE, and stage formatting methods
    # are provided by the corresponding Mixins above.
