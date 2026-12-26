# src/rhosocial/activerecord/backend/impl/snowflake/expression/statements/ddl/policy.py
"""Snowflake governance policy/tag DDL expressions.

Covers typed ALTER TABLE statements for column/tag and row access policy
governance actions:

- Column tag set/unset: ALTER TABLE ... MODIFY COLUMN <col> SET/UNSET TAG
- Column masking policy set/unset: ALTER TABLE ... MODIFY COLUMN <col>
  SET/UNSET MASKING POLICY
- Row access policy add/drop: ALTER TABLE ... ADD/DROP ROW ACCESS POLICY
- Drop all row access policies: ALTER TABLE ... DROP ALL ROW ACCESS POLICIES

Feature Source: Snowflake native (not SQL standard)

Official Documentation:
- ALTER TABLE: https://docs.snowflake.com/en/sql-reference/sql/alter-table
- ALTER TABLE ... ALTER COLUMN: https://docs.snowflake.com/en/sql-reference/sql/alter-table-column
"""

from typing import TYPE_CHECKING, Mapping, Optional, Sequence, Tuple

from rhosocial.activerecord.backend.expression.bases.bases import BaseExpression
from rhosocial.activerecord.backend.expression.objects import Table

if TYPE_CHECKING:  # pragma: no cover
    from rhosocial.activerecord.backend.dialect import SQLDialectBase


__all__ = [
    "SnowflakeSetColumnTagStatement",
    "SnowflakeUnsetColumnTagStatement",
    "SnowflakeSetMaskingPolicyStatement",
    "SnowflakeUnsetMaskingPolicyStatement",
    "SnowflakeAddRowAccessPolicyStatement",
    "SnowflakeDropRowAccessPolicyStatement",
    "SnowflakeDropAllRowAccessPoliciesStatement",
]


def _coerce_tag_pairs(tags: Mapping[str, str]) -> Tuple[Tuple[str, str], ...]:
    """Validate and freeze tag name/value pairs."""
    if not tags:
        raise ValueError("tags must contain at least one tag name/value pair")
    pairs = []
    for name, value in tags.items():
        if not isinstance(name, str) or not name:
            raise TypeError("tag names must be non-empty strings")
        if not isinstance(value, str):
            raise TypeError(f"tag value for {name!r} must be a string")
        pairs.append((name, value))
    return tuple(pairs)


def _coerce_name_list(names: Sequence[str], *, field: str) -> Tuple[str, ...]:
    """Validate and freeze a non-empty sequence of names."""
    if not names:
        raise ValueError(f"{field} must contain at least one name")
    result = []
    for name in names:
        if not isinstance(name, str) or not name:
            raise TypeError(f"{field} entries must be non-empty strings")
        result.append(name)
    return tuple(result)


class SnowflakeSetColumnTagStatement(BaseExpression):
    """ALTER TABLE ... MODIFY COLUMN <col> SET TAG <tag> = '<value>' [, ...]."""

    def __init__(
        self,
        dialect: "SQLDialectBase",
        table: Table,
        column_name: str,
        tags: Mapping[str, str],
    ) -> None:
        super().__init__(dialect)
        if not isinstance(table, Table):
            raise TypeError(f"table must be a Table, got {type(table).__name__}")
        if not isinstance(column_name, str) or not column_name:
            raise TypeError("column_name must be a non-empty string")
        self.table = table
        self.column_name = column_name
        self.tags = _coerce_tag_pairs(tags)

    @property
    def format_method(self) -> str:
        return "format_set_column_tag_statement"


class SnowflakeUnsetColumnTagStatement(BaseExpression):
    """ALTER TABLE ... MODIFY COLUMN <col> UNSET TAG <tag> [, ...]."""

    def __init__(
        self,
        dialect: "SQLDialectBase",
        table: Table,
        column_name: str,
        tag_names: Sequence[str],
    ) -> None:
        super().__init__(dialect)
        if not isinstance(table, Table):
            raise TypeError(f"table must be a Table, got {type(table).__name__}")
        if not isinstance(column_name, str) or not column_name:
            raise TypeError("column_name must be a non-empty string")
        self.table = table
        self.column_name = column_name
        self.tag_names = _coerce_name_list(tag_names, field="tag_names")

    @property
    def format_method(self) -> str:
        return "format_unset_column_tag_statement"


class SnowflakeSetMaskingPolicyStatement(BaseExpression):
    """ALTER TABLE ... MODIFY COLUMN <col> SET MASKING POLICY <policy> [USING (...) ] [FORCE]."""

    def __init__(
        self,
        dialect: "SQLDialectBase",
        table: Table,
        column_name: str,
        policy_name: str,
        *,
        using_columns: Optional[Sequence[str]] = None,
        force: bool = False,
    ) -> None:
        super().__init__(dialect)
        if not isinstance(table, Table):
            raise TypeError(f"table must be a Table, got {type(table).__name__}")
        if not isinstance(column_name, str) or not column_name:
            raise TypeError("column_name must be a non-empty string")
        if not isinstance(policy_name, str) or not policy_name:
            raise TypeError("policy_name must be a non-empty string")
        if force is not False and force is not True:
            raise TypeError("force must be a bool")
        self.table = table
        self.column_name = column_name
        self.policy_name = policy_name
        self.using_columns = (
            None
            if using_columns is None
            else _coerce_name_list(using_columns, field="using_columns")
        )
        self.force = force

    @property
    def format_method(self) -> str:
        return "format_set_masking_policy_statement"


class SnowflakeUnsetMaskingPolicyStatement(BaseExpression):
    """ALTER TABLE ... MODIFY COLUMN <col> UNSET MASKING POLICY."""

    def __init__(
        self,
        dialect: "SQLDialectBase",
        table: Table,
        column_name: str,
    ) -> None:
        super().__init__(dialect)
        if not isinstance(table, Table):
            raise TypeError(f"table must be a Table, got {type(table).__name__}")
        if not isinstance(column_name, str) or not column_name:
            raise TypeError("column_name must be a non-empty string")
        self.table = table
        self.column_name = column_name

    @property
    def format_method(self) -> str:
        return "format_unset_masking_policy_statement"


class SnowflakeAddRowAccessPolicyStatement(BaseExpression):
    """ALTER TABLE ... ADD ROW ACCESS POLICY <policy> ON (<cols>)."""

    def __init__(
        self,
        dialect: "SQLDialectBase",
        table: Table,
        policy_name: str,
        on_columns: Sequence[str],
    ) -> None:
        super().__init__(dialect)
        if not isinstance(table, Table):
            raise TypeError(f"table must be a Table, got {type(table).__name__}")
        if not isinstance(policy_name, str) or not policy_name:
            raise TypeError("policy_name must be a non-empty string")
        self.table = table
        self.policy_name = policy_name
        self.on_columns = _coerce_name_list(on_columns, field="on_columns")

    @property
    def format_method(self) -> str:
        return "format_add_row_access_policy_statement"


class SnowflakeDropRowAccessPolicyStatement(BaseExpression):
    """ALTER TABLE ... DROP ROW ACCESS POLICY <policy>."""

    def __init__(
        self,
        dialect: "SQLDialectBase",
        table: Table,
        policy_name: str,
    ) -> None:
        super().__init__(dialect)
        if not isinstance(table, Table):
            raise TypeError(f"table must be a Table, got {type(table).__name__}")
        if not isinstance(policy_name, str) or not policy_name:
            raise TypeError("policy_name must be a non-empty string")
        self.table = table
        self.policy_name = policy_name

    @property
    def format_method(self) -> str:
        return "format_drop_row_access_policy_statement"


class SnowflakeDropAllRowAccessPoliciesStatement(BaseExpression):
    """ALTER TABLE ... DROP ALL ROW ACCESS POLICIES."""

    def __init__(
        self,
        dialect: "SQLDialectBase",
        table: Table,
    ) -> None:
        super().__init__(dialect)
        if not isinstance(table, Table):
            raise TypeError(f"table must be a Table, got {type(table).__name__}")
        self.table = table

    @property
    def format_method(self) -> str:
        return "format_drop_all_row_access_policies_statement"
