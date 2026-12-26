# src/rhosocial/activerecord/backend/impl/snowflake/expression/statements/ddl/__init__.py
"""Snowflake DDL expression namespace.

Public names are re-exported lazily (PEP 562): importing this package does not
import any concrete submodule. Each name resolves to the module that declares
it and is cached on first access.

Modules: file_format, materialized_view, pipe, policy, routine, stage, stream,
task, table_swap, type, undrop, warehouse_options, warehouse.
"""

import importlib

_EXPORTS = {
    'SnowflakeAlterFileFormatStatement': '.file_format',
    'SnowflakeAlterPipeMode': '.pipe',
    'SnowflakeAlterPipeStatement': '.pipe',
    'SnowflakeAlterStageStatement': '.stage',
    'SnowflakeAlterTaskMode': '.task',
    'SnowflakeAlterTaskStatement': '.task',
    'SnowflakeAlterTypeExpression': '.type',
    'SnowflakeAlterWarehouseMode': '.warehouse',
    'SnowflakeAlterWarehouseStatement': '.warehouse',
    'SnowflakeCopyIntoMode': '.stage',
    'SnowflakeCopyIntoStatement': '.stage',
    'SnowflakeCreateFileFormatStatement': '.file_format',
    'SnowflakeCreateFunctionStatement': '.routine',
    'SnowflakeCreateMaterializedViewStatement': '.materialized_view',
    'SnowflakeCreatePipeStatement': '.pipe',
    'SnowflakeCreateProcedureStatement': '.routine',
    'SnowflakeCreateStageStatement': '.stage',
    'SnowflakeCreateStreamStatement': '.stream',
    'SnowflakeCreateTaskStatement': '.task',
    'SnowflakeCreateTypeExpression': '.type',
    'SnowflakeCreateWarehouseStatement': '.warehouse',
    'SnowflakeDropFileFormatStatement': '.file_format',
    'SnowflakeDropPipeStatement': '.pipe',
    'SnowflakeDropRoutineStatement': '.routine',
    'SnowflakeDropStageStatement': '.stage',
    'SnowflakeDropStreamStatement': '.stream',
    'SnowflakeDropTaskStatement': '.task',
    'SnowflakeDropTypeExpression': '.type',
    'SnowflakeDropWarehouseStatement': '.warehouse',
    'SnowflakeExecuteTaskStatement': '.task',
    'SnowflakeFileFormatType': '.file_format',
    'SnowflakeObjectTypeDefinition': '.type',
    'SnowflakeRoutineExecuteAs': '.routine',
    'SnowflakeRoutineLanguage': '.routine',
    'SnowflakeRoutineType': '.routine',
    'SnowflakeScalarTypeDefinition': '.type',
    'SnowflakeSetTypeCommentAction': '.type',
    'SnowflakeStreamObjectType': '.stream',
    'SnowflakeSwapTableStatement': '.table_swap',
    'SnowflakeAddRowAccessPolicyStatement': '.policy',
    'SnowflakeDropAllRowAccessPoliciesStatement': '.policy',
    'SnowflakeDropRowAccessPolicyStatement': '.policy',
    'SnowflakeSetColumnTagStatement': '.policy',
    'SnowflakeSetMaskingPolicyStatement': '.policy',
    'SnowflakeUnsetColumnTagStatement': '.policy',
    'SnowflakeUnsetMaskingPolicyStatement': '.policy',
    'SnowflakeTypeField': '.type',
    'SnowflakeUndropObjectType': '.undrop',
    'SnowflakeUndropStatement': '.undrop',
    'SnowflakeUnsetTypeCommentAction': '.type',
    'SnowflakeWarehouseOptionsExpression': '.warehouse_options',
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
    module = importlib.import_module(module_name, __name__)
    value = vars(module).get(name, _MISSING)
    if value is _MISSING:
        raise AttributeError("module %r has no attribute %r" % (__name__, name))
    _CACHE[name] = value
    return value
