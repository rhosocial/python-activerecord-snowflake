# src/rhosocial/activerecord/backend/impl/snowflake/expression/statements/__init__.py
"""Expression namespace: statements.

Snowflake statement nodes.

Public names are re-exported lazily (PEP 562): importing this package does not
import any concrete submodule, so the namespace cannot take part in an import
cycle. Each name resolves to the module that declares it and is cached on
first access.
"""

import importlib

_EXPORTS = {
    'SnowflakeAlterFileFormatStatement': 'ddl.file_format',
    'SnowflakeAlterPipeMode': 'ddl.pipe',
    'SnowflakeAlterPipeStatement': 'ddl.pipe',
    'SnowflakeAlterStageStatement': 'ddl.stage',
    'SnowflakeAlterTaskMode': 'ddl.task',
    'SnowflakeAlterTaskStatement': 'ddl.task',
    'SnowflakeAlterTypeExpression': 'ddl.type',
    'SnowflakeAlterWarehouseMode': 'ddl.warehouse',
    'SnowflakeAlterWarehouseStatement': 'ddl.warehouse',
    'SnowflakeCopyIntoMode': 'ddl.stage',
    'SnowflakeCopyIntoStatement': 'ddl.stage',
    'SnowflakeCreateDatabaseExpression': 'database',
    'SnowflakeCreateFileFormatStatement': 'ddl.file_format',
    'SnowflakeCreateFunctionStatement': 'ddl.routine',
    'SnowflakeCreateMaterializedViewStatement': 'ddl.materialized_view',
    'SnowflakeCreatePipeStatement': 'ddl.pipe',
    'SnowflakeCreateProcedureStatement': 'ddl.routine',
    'SnowflakeCreateStageStatement': 'ddl.stage',
    'SnowflakeCreateStreamStatement': 'ddl.stream',
    'SnowflakeCreateTableOptions': 'table_options',
    'SnowflakeCreateTaskStatement': 'ddl.task',
    'SnowflakeCreateTypeExpression': 'ddl.type',
    'SnowflakeCreateWarehouseStatement': 'ddl.warehouse',
    'SnowflakeDropFileFormatStatement': 'ddl.file_format',
    'SnowflakeDropPipeStatement': 'ddl.pipe',
    'SnowflakeDropRoutineStatement': 'ddl.routine',
    'SnowflakeDropStageStatement': 'ddl.stage',
    'SnowflakeDropStreamStatement': 'ddl.stream',
    'SnowflakeDropTaskStatement': 'ddl.task',
    'SnowflakeDropTypeExpression': 'ddl.type',
    'SnowflakeDropWarehouseStatement': 'ddl.warehouse',
    'SnowflakeExecuteTaskStatement': 'ddl.task',
    'SnowflakeFileFormatType': 'ddl.file_format',
    'SnowflakeInsertExpression': 'dml',
    'SnowflakeNextvalExpression': 'sequence',
    'SnowflakeObjectTypeDefinition': 'ddl.type',
    'SnowflakeRoutineExecuteAs': 'ddl.routine',
    'SnowflakeRoutineLanguage': 'ddl.routine',
    'SnowflakeRoutineType': 'ddl.routine',
    'SnowflakeScalarTypeDefinition': 'ddl.type',
    'SnowflakeSetTypeCommentAction': 'ddl.type',
    'SnowflakeStreamObjectType': 'ddl.stream',
    'SnowflakeTypeField': 'ddl.type',
    'SnowflakeUndropObjectType': 'ddl.undrop',
    'SnowflakeUndropStatement': 'ddl.undrop',
    'SnowflakeUnsetTypeCommentAction': 'ddl.type',
    'SnowflakeWarehouseOptionsExpression': 'ddl.warehouse_options',
}
_CACHE = {}
_MISSING = object()


def __getattr__(name):
    """Resolve a public name from this namespace's modules, lazily."""
    module_name = _EXPORTS.get(name)
    if module_name is None:
        raise AttributeError("module %r has no attribute %r" % (__name__, name))
    if name in _CACHE:
        return _CACHE[name]
    module = importlib.import_module("." + module_name, __name__)
    value = vars(module).get(name, _MISSING)
    if value is _MISSING:
        resolver = vars(module).get("__getattr__")
        if resolver is None:
            raise AttributeError("module %r has no attribute %r" % (__name__, name))
        value = resolver(name)
    _CACHE[name] = value
    return value
