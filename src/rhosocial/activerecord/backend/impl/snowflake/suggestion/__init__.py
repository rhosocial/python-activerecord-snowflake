# src/rhosocial/activerecord/backend/impl/snowflake/suggestion/__init__.py
"""Snowflake's suggestion answers, one module each.

Every ``suggest_*`` implementation on this backend lives here, in the fixed
suggestion namespace. Each mixin returns the frozen dataclasses core defines in
``backend.suggestion.definitions``. The dialect and backend compose them as
bases, so a caller still reaches the methods through ``SnowflakeDialect`` /
``SnowflakeBackend``. Keeping the answers here, out of the capability mixins,
leaves the capability modules to state *what the server can do* while these
state which route a caller should take -- which class a Python type becomes,
which mechanism an INSERT uses to hand the new record back, or what a change
point should do.
"""

from .batch_limits_suggestion import SnowflakeBatchLimitsSuggestionMixin
from .column_reorder_suggestion import SnowflakeColumnReorderSuggestionMixin
from .column_type_suggestion import SnowflakeColumnTypeSuggestionMixin
from .create_table_layout_suggestion import SnowflakeCreateTableLayoutSuggestionMixin
from .create_table_suggestion import SnowflakeCreateTableSuggestionMixin
from .alter_table_suggestion import SnowflakeAlterTableSuggestionMixin
from .alter_column_suggestion import SnowflakeAlterColumnSuggestionMixin
from .alter_comment_suggestion import SnowflakeAlterCommentSuggestionMixin
from .alter_constraint_suggestion import SnowflakeAlterConstraintSuggestionMixin
from .alter_sequence_suggestion import SnowflakeAlterSequenceSuggestionMixin
from .alter_table_level_suggestion import SnowflakeAlterTableLevelSuggestionMixin
from .data_adapter_suggestion import SnowflakeDataAdapterSuggestionMixin
from .data_type_suggestion import SnowflakeDataTypeSuggestionMixin
from .dml_returning_suggestion import SnowflakeDMLReturningSuggestionMixin
from .drop_table_suggestion import SnowflakeDropTableSuggestionMixin
from .function_suggestion import SnowflakeFunctionSuggestionMixin
from .generated_key_suggestion import SnowflakeGeneratedKeySuggestionMixin
from .partition_add_suggestion import SnowflakePartitionAddSuggestionMixin
from .partition_build_suggestion import SnowflakePartitionBuildSuggestionMixin
from .partition_drop_suggestion import SnowflakePartitionDropSuggestionMixin
from .partition_merge_suggestion import SnowflakePartitionMergeSuggestionMixin
from .partition_remove_partitioning_suggestion import (
    SnowflakePartitionRemovePartitioningSuggestionMixin,
)
from .partition_retention_suggestion import SnowflakePartitionRetentionSuggestionMixin
from .partition_scheme_change_suggestion import (
    SnowflakePartitionSchemeChangeSuggestionMixin,
)
from .partition_split_suggestion import SnowflakePartitionSplitSuggestionMixin
from .partition_table_drop_suggestion import SnowflakePartitionTableDropSuggestionMixin
from .specific_column_type_suggestion import SnowflakeSpecificColumnTypeSuggestionMixin
from .specific_data_adapter_suggestion import SnowflakeSpecificDataAdapterSuggestionMixin
from .specific_data_type_suggestion import SnowflakeSpecificDataTypeSuggestionMixin
from .string_concatenation_suggestion import SnowflakeStringConcatenationSuggestionMixin
from .substitute_type_suggestion import SnowflakeSubstituteTypeSuggestionMixin
from .table_constraint_change_suggestion import (
    SnowflakeTableConstraintChangeSuggestionMixin,
)
from .table_index_change_suggestion import SnowflakeTableIndexChangeSuggestionMixin
from .table_reshape_suggestion import SnowflakeTableReshapeSuggestionMixin

__all__ = [
    "SnowflakeBatchLimitsSuggestionMixin",
    "SnowflakeColumnReorderSuggestionMixin",
    "SnowflakeColumnTypeSuggestionMixin",
    "SnowflakeCreateTableLayoutSuggestionMixin",
    "SnowflakeDataAdapterSuggestionMixin",
    "SnowflakeDataTypeSuggestionMixin",
    "SnowflakeDMLReturningSuggestionMixin",
    "SnowflakeFunctionSuggestionMixin",
    "SnowflakeGeneratedKeySuggestionMixin",
    "SnowflakePartitionAddSuggestionMixin",
    "SnowflakePartitionBuildSuggestionMixin",
    "SnowflakePartitionDropSuggestionMixin",
    "SnowflakePartitionMergeSuggestionMixin",
    "SnowflakePartitionRetentionSuggestionMixin",
    "SnowflakePartitionSchemeChangeSuggestionMixin",
    "SnowflakePartitionSplitSuggestionMixin",
    "SnowflakePartitionRemovePartitioningSuggestionMixin",
    "SnowflakePartitionTableDropSuggestionMixin",
    "SnowflakeCreateTableSuggestionMixin",
    "SnowflakeAlterTableSuggestionMixin",
    "SnowflakeAlterColumnSuggestionMixin",
    "SnowflakeAlterCommentSuggestionMixin",
    "SnowflakeAlterConstraintSuggestionMixin",
    "SnowflakeAlterSequenceSuggestionMixin",
    "SnowflakeAlterTableLevelSuggestionMixin",
    "SnowflakeDropTableSuggestionMixin",
    "SnowflakeSpecificColumnTypeSuggestionMixin",
    "SnowflakeSpecificDataAdapterSuggestionMixin",
    "SnowflakeSpecificDataTypeSuggestionMixin",
    "SnowflakeStringConcatenationSuggestionMixin",
    "SnowflakeSubstituteTypeSuggestionMixin",
    "SnowflakeTableConstraintChangeSuggestionMixin",
    "SnowflakeTableIndexChangeSuggestionMixin",
    "SnowflakeTableReshapeSuggestionMixin",
]
