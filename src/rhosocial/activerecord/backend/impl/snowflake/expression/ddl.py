# src/rhosocial/activerecord/backend/impl/snowflake/expression/ddl.py
"""Snowflake migration-facing DDL surface.

Re-exports base DDL statements/actions and Snowflake-specific DDL statements.
Import migration DDL from this module so migrations stay bound to the Snowflake
backend's own expression namespace.
"""

from rhosocial.activerecord.backend.expression.statements.ddl_table import (
    CreateTableStatement,
    DropTableStatement,
)
from rhosocial.activerecord.backend.expression.statements.ddl_alter import (
    AlterTableStatement,
    AlterTableAction,
    AlterTableActionType,
    AddColumnAction,
    DropColumnAction,
    AlterColumnAction,
    AddTableConstraintAction,
    DropTableConstraintAction,
    RenameTableAction,
    RenameColumnAction,
    ColumnAlterOperation,
)
from rhosocial.activerecord.backend.expression.statements.ddl_view import (
    CreateViewStatement,
    DropViewStatement,
    CreateMaterializedViewStatement,
    DropMaterializedViewStatement,
)
from rhosocial.activerecord.backend.expression.statements.ddl_schema import (
    CreateSchemaStatement,
    DropSchemaStatement,
)
from rhosocial.activerecord.backend.expression.statements.ddl_sequence import (
    CreateSequenceStatement,
    DropSequenceStatement,
    AlterSequenceStatement,
)
from rhosocial.activerecord.backend.expression.statements.ddl_database import (
    CreateDatabaseStatement,
    DropDatabaseStatement,
    AlterDatabaseStatement,
)
from rhosocial.activerecord.backend.expression.statements.ddl_truncate import (
    TruncateStatement,
)

from .statements.database import SnowflakeCreateDatabaseExpression
from .statements.table_options import SnowflakeCreateTableOptions
from .query_parts.partition import (
    SnowflakeAlterTableClusteringStatement,
    SnowflakeClusterByClause,
)
from .statements.ddl.materialized_view import (
    SnowflakeCreateMaterializedViewStatement,
)
from .statements.ddl.routine import (
    SnowflakeCreateProcedureStatement,
    SnowflakeCreateFunctionStatement,
    SnowflakeDropRoutineStatement,
)
from .statements.ddl.file_format import (
    SnowflakeCreateFileFormatStatement,
    SnowflakeAlterFileFormatStatement,
    SnowflakeDropFileFormatStatement,
)
from .statements.ddl.stage import (
    SnowflakeCreateStageStatement,
    SnowflakeAlterStageStatement,
    SnowflakeDropStageStatement,
)
from .statements.ddl.pipe import (
    SnowflakeCreatePipeStatement,
    SnowflakeAlterPipeStatement,
    SnowflakeDropPipeStatement,
)

__all__ = [
    "CreateTableStatement",
    "DropTableStatement",
    "TruncateStatement",
    "AlterTableStatement",
    "AlterTableAction",
    "AlterTableActionType",
    "AddColumnAction",
    "DropColumnAction",
    "AlterColumnAction",
    "AddTableConstraintAction",
    "DropTableConstraintAction",
    "RenameTableAction",
    "RenameColumnAction",
    "ColumnAlterOperation",
    "CreateViewStatement",
    "DropViewStatement",
    "CreateMaterializedViewStatement",
    "DropMaterializedViewStatement",
    "CreateSchemaStatement",
    "DropSchemaStatement",
    "CreateSequenceStatement",
    "DropSequenceStatement",
    "AlterSequenceStatement",
    "CreateDatabaseStatement",
    "DropDatabaseStatement",
    "AlterDatabaseStatement",
    "SnowflakeCreateDatabaseExpression",
    "SnowflakeCreateTableOptions",
    "SnowflakeAlterTableClusteringStatement",
    "SnowflakeClusterByClause",
    "SnowflakeCreateMaterializedViewStatement",
    "SnowflakeCreateProcedureStatement",
    "SnowflakeCreateFunctionStatement",
    "SnowflakeDropRoutineStatement",
    "SnowflakeCreateFileFormatStatement",
    "SnowflakeAlterFileFormatStatement",
    "SnowflakeDropFileFormatStatement",
    "SnowflakeCreateStageStatement",
    "SnowflakeAlterStageStatement",
    "SnowflakeDropStageStatement",
    "SnowflakeCreatePipeStatement",
    "SnowflakeAlterPipeStatement",
    "SnowflakeDropPipeStatement",
]
