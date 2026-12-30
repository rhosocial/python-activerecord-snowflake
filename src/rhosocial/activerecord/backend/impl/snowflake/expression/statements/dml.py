# src/rhosocial/activerecord/backend/impl/snowflake/expression/statements/dml.py
"""Snowflake-specific DML expression classes."""

from typing import TYPE_CHECKING, Optional

from rhosocial.activerecord.backend.expression.statements import InsertStatement

if TYPE_CHECKING:  # pragma: no cover
    from rhosocial.activerecord.backend.dialect import SQLDialectBase
    from rhosocial.activerecord.backend.expression.query_parts.partition_selection import (
        PartitionSelection,
    )


class SnowflakeInsertExpression(InsertStatement):
    """A Snowflake INSERT statement extending the generic one.

    Snowflake supports ``INSERT OVERWRITE INTO`` which truncates the target
    table inside the same transaction; the flag lives here as a typed field and
    is formatted by ``SnowflakeDMLMixin.format_insert_statement``.
    """

    def __init__(
        self,
        dialect: "SQLDialectBase",
        into,
        source,
        columns=None,
        *,
        on_conflict=None,
        returning=None,
        partition: Optional["PartitionSelection"] = None,
        overwrite: bool = False,
    ):
        super().__init__(
            dialect,
            into=into,
            source=source,
            columns=columns,
            on_conflict=on_conflict,
            returning=returning,
            partition=partition,
        )
        self.overwrite = overwrite


__all__ = [
    "SnowflakeInsertExpression",
]
