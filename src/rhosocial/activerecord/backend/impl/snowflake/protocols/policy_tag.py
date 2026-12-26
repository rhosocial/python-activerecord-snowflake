# src/rhosocial/activerecord/backend/impl/snowflake/protocols/policy_tag.py
"""Snowflake governance policy/tag DDL protocol.

Feature Source: Snowflake native (not SQL standard)

Covers ALTER TABLE governance actions for column tags, column masking policies,
and table row access policies.

Official Documentation:
- ALTER TABLE: https://docs.snowflake.com/en/sql-reference/sql/alter-table
- ALTER TABLE ... ALTER COLUMN: https://docs.snowflake.com/en/sql-reference/sql/alter-table-column
"""

from typing import Protocol, Tuple, runtime_checkable, TYPE_CHECKING

if TYPE_CHECKING:
    from ..expression.statements.ddl.policy import (
        SnowflakeAddRowAccessPolicyStatement,
        SnowflakeDropAllRowAccessPoliciesStatement,
        SnowflakeDropRowAccessPolicyStatement,
        SnowflakeSetColumnTagStatement,
        SnowflakeSetMaskingPolicyStatement,
        SnowflakeUnsetColumnTagStatement,
        SnowflakeUnsetMaskingPolicyStatement,
    )


@runtime_checkable
class SnowflakePolicyTagSupport(Protocol):
    """Snowflake column/tag and row access policy ALTER TABLE support."""

    def supports_policy_tag_ddl(self) -> bool:
        """Whether policy/tag governance ALTER TABLE statements are supported."""
        ...

    def format_set_column_tag_statement(
        self, expr: "SnowflakeSetColumnTagStatement"
    ) -> Tuple[str, tuple]:
        """Format ALTER TABLE ... MODIFY COLUMN ... SET TAG."""
        ...

    def format_unset_column_tag_statement(
        self, expr: "SnowflakeUnsetColumnTagStatement"
    ) -> Tuple[str, tuple]:
        """Format ALTER TABLE ... MODIFY COLUMN ... UNSET TAG."""
        ...

    def format_set_masking_policy_statement(
        self, expr: "SnowflakeSetMaskingPolicyStatement"
    ) -> Tuple[str, tuple]:
        """Format ALTER TABLE ... MODIFY COLUMN ... SET MASKING POLICY."""
        ...

    def format_unset_masking_policy_statement(
        self, expr: "SnowflakeUnsetMaskingPolicyStatement"
    ) -> Tuple[str, tuple]:
        """Format ALTER TABLE ... MODIFY COLUMN ... UNSET MASKING POLICY."""
        ...

    def format_add_row_access_policy_statement(
        self, expr: "SnowflakeAddRowAccessPolicyStatement"
    ) -> Tuple[str, tuple]:
        """Format ALTER TABLE ... ADD ROW ACCESS POLICY."""
        ...

    def format_drop_row_access_policy_statement(
        self, expr: "SnowflakeDropRowAccessPolicyStatement"
    ) -> Tuple[str, tuple]:
        """Format ALTER TABLE ... DROP ROW ACCESS POLICY."""
        ...

    def format_drop_all_row_access_policies_statement(
        self, expr: "SnowflakeDropAllRowAccessPoliciesStatement"
    ) -> Tuple[str, tuple]:
        """Format ALTER TABLE ... DROP ALL ROW ACCESS POLICIES."""
        ...
