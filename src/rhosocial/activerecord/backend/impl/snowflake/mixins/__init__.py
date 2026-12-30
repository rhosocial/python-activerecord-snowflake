# src/rhosocial/activerecord/backend/impl/snowflake/mixins/__init__.py
"""Snowflake dialect-specific Mixin implementations.

This package provides shared non-I/O mixin classes for the Snowflake backend,
including backend mixin, transaction mixin, concurrency mixins, and
Snowflake-specific feature mixins for time travel, VARIANT, ARRAY,
CLONE, stage, warehouse, stream, task, pipe, file format, routine,
undrop, materialized view, table modifiers support.
"""

from ..suggestion import (
    SnowflakeColumnReorderSuggestionMixin,
    SnowflakeCreateTableLayoutSuggestionMixin,
    SnowflakeCreateTableSuggestionMixin,
    SnowflakeDropTableSuggestionMixin,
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
)
from .array import SnowflakeArrayMixin
from .backend import SnowflakeBackendMixin
from .clone import SnowflakeCloneMixin
from .namespace import SnowflakeNamespaceMixin
from .dml import SnowflakeDMLMixin
from .file_format import SnowflakeFileFormatMixin
from .introspection import SnowflakeIntrospectionMixin
from .materialized_view import SnowflakeMaterializedViewMixin
from .partition import SnowflakePartitionMixin
from .pipe import SnowflakePipeMixin
from .pivot import SnowflakePivotMixin
from .routine import SnowflakeRoutineMixin
from .sample import SnowflakeSampleMixin
from .show import SnowflakeShowMixin
from .stage import SnowflakeStageMixin
from .stream import SnowflakeStreamMixin
from .ddl_table_modifier import SnowflakeTableModifierMixin
from .policy_tag import SnowflakePolicyTagMixin
from .task import SnowflakeTaskMixin
from .time_travel import SnowflakeTimeTravelMixin
from .transaction import (
    AsyncSnowflakeConcurrencyMixin,
    SnowflakeConcurrencyMixin,
    SnowflakeTransactionMixin,
)
from .undrop import SnowflakeUndropMixin
from .variant import SnowflakeVariantMixin
from .data_type import SnowflakeTypeSupportMixin
from .database_assigned_column import SnowflakeDatabaseAssignedColumnMixin
from .column_type import SnowflakeColumnTypeMixin
from .data_type_suggestions import SnowflakeDataTypeSuggestionsMixin
from .warehouse import SnowflakeWarehouseMixin
from .ddl import SnowflakeAlterColumnModifierMixin
from .ddl_type import SnowflakeTypeDDLMixin
from .index import SnowflakeIndexMixin
# New mixins from dialect.py split
from .datetime import SnowflakeDateTimeMixin
from .collation import SnowflakeCollationMixin
from .trim import SnowflakeTrimMixin
from .set_operation import SnowflakeSetOperationMixin
from .dql import SnowflakeDQLMixin
from .capabilities import SnowflakeCapabilityMixin
from .constraint import SnowflakeConstraintMixin
from .ilike import SnowflakeILIKEMixin
from .generated_column import SnowflakeGeneratedColumnMixin
from .ordered_set_aggregation import SnowflakeOrderedSetAggregationMixin
from .truncate import SnowflakeTruncateMixin
from .wildcard import SnowflakeWildcardMixin
from .literal import SnowflakeLiteralValueMixin
from .schema import SnowflakeSchemaMixin
from .ddl_database import SnowflakeDatabaseMixin
from .sequence import SnowflakeSequenceMixin
from .lateral_join import SnowflakeLateralJoinMixin
from .merge import SnowflakeMergeMixin

__all__ = [
    'SnowflakeCreateTableLayoutSuggestionMixin',
    'SnowflakePartitionBuildSuggestionMixin',
    'SnowflakePartitionAddSuggestionMixin',
    'SnowflakePartitionDropSuggestionMixin',
    'SnowflakePartitionRetentionSuggestionMixin',
    'SnowflakePartitionTableDropSuggestionMixin',
    'SnowflakePartitionRemovePartitioningSuggestionMixin',
    'SnowflakePartitionSplitSuggestionMixin',
    'SnowflakePartitionMergeSuggestionMixin',
    'SnowflakeCreateTableSuggestionMixin',
    'SnowflakeDropTableSuggestionMixin',
    'SnowflakeStringConcatenationSuggestionMixin',
    'SnowflakeColumnReorderSuggestionMixin',
    'SnowflakeTableConstraintChangeSuggestionMixin',
    'SnowflakeTableIndexChangeSuggestionMixin',
    'SnowflakeTableReshapeSuggestionMixin',
    'SnowflakePartitionSchemeChangeSuggestionMixin',
    "SnowflakeArrayMixin",
    "SnowflakeBackendMixin",
    "SnowflakeCloneMixin",
    "SnowflakeDMLMixin",
    "SnowflakeFileFormatMixin",
    "SnowflakeIntrospectionMixin",
    "SnowflakeMaterializedViewMixin",
    "SnowflakeNamespaceMixin",
    "SnowflakePartitionMixin",
    "SnowflakePipeMixin",
    "SnowflakePivotMixin",
    "SnowflakeRoutineMixin",
    "SnowflakeSampleMixin",
    "SnowflakeShowMixin",
    "SnowflakeStageMixin",
    "SnowflakeStreamMixin",
    "SnowflakeTableModifierMixin",
    "SnowflakePolicyTagMixin",
    "SnowflakeTaskMixin",
    "SnowflakeTimeTravelMixin",
    "SnowflakeTransactionMixin",
    "SnowflakeConcurrencyMixin",
    "AsyncSnowflakeConcurrencyMixin",
    "SnowflakeUndropMixin",
    "SnowflakeVariantMixin",
    "SnowflakeTypeSupportMixin",
    "SnowflakeDatabaseAssignedColumnMixin",
    "SnowflakeColumnTypeMixin",
    "SnowflakeWarehouseMixin",
    "SnowflakeAlterColumnModifierMixin",
    "SnowflakeTypeDDLMixin",
    "SnowflakeIndexMixin",
    "SnowflakeDataTypeSuggestionsMixin",
    "SnowflakeDateTimeMixin",
    "SnowflakeCollationMixin",
    "SnowflakeTrimMixin",
    "SnowflakeSetOperationMixin",
    "SnowflakeDQLMixin",
    "SnowflakeCapabilityMixin",
    "SnowflakeConstraintMixin",
    "SnowflakeILIKEMixin",
    "SnowflakeGeneratedColumnMixin",
    "SnowflakeOrderedSetAggregationMixin",
    "SnowflakeTruncateMixin",
    "SnowflakeWildcardMixin",
    "SnowflakeLiteralValueMixin",
    "SnowflakeSchemaMixin",
    "SnowflakeDatabaseMixin",
    "SnowflakeSequenceMixin",
    "SnowflakeLateralJoinMixin",
    "SnowflakeMergeMixin",
]
