# src/rhosocial/activerecord/backend/impl/snowflake/mixins/policy_tag.py
"""Snowflake governance policy/tag DDL formatting mixin.

Feature Source: Snowflake native (not SQL standard)

Official Documentation:
- ALTER TABLE: https://docs.snowflake.com/en/sql-reference/sql/alter-table
- ALTER TABLE ... ALTER COLUMN: https://docs.snowflake.com/en/sql-reference/sql/alter-table-column
"""

from typing import Tuple, TYPE_CHECKING

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError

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


class SnowflakePolicyTagMixin:
    """Mixin for Snowflake column/tag and row access policy ALTER TABLE DDL."""

    __capability_group__ = "policy_tag"
    __capability_gate__ = True

    def supports_policy_tag(self) -> bool:
        """Snowflake supports policy/tag governance ALTER TABLE statements."""
        return True

    def validate_policy_tag_gate(self) -> bool:
        """One check: this dialect renders the feature. Returns True or raises."""
        if not self.supports_policy_tag():
            raise UnsupportedFeatureError(self.name, "policy/tag governance DDL")
        return True

    def _format_table_and_column(self, table, column_name: str) -> Tuple[str, str]:
        table_sql, _ = table.to_sql()
        return table_sql, self.format_identifier(column_name)

    def format_set_column_tag_statement(
        self, expr: "SnowflakeSetColumnTagStatement"
    ) -> Tuple[str, tuple]:
        self.validate_policy_tag_gate()
        table_sql, col_sql = self._format_table_and_column(expr.table, expr.column_name)
        assignments = ", ".join(
            f"{self.format_identifier(name)} = '{self.escape_sql_string(value)}'"
            for name, value in expr.tags
        )
        return f"ALTER TABLE {table_sql} MODIFY COLUMN {col_sql} SET TAG {assignments}", ()

    def format_unset_column_tag_statement(
        self, expr: "SnowflakeUnsetColumnTagStatement"
    ) -> Tuple[str, tuple]:
        self.validate_policy_tag_gate()
        table_sql, col_sql = self._format_table_and_column(expr.table, expr.column_name)
        names = ", ".join(self.format_identifier(name) for name in expr.tag_names)
        return f"ALTER TABLE {table_sql} MODIFY COLUMN {col_sql} UNSET TAG {names}", ()

    def format_set_masking_policy_statement(
        self, expr: "SnowflakeSetMaskingPolicyStatement"
    ) -> Tuple[str, tuple]:
        self.validate_policy_tag_gate()
        table_sql, col_sql = self._format_table_and_column(expr.table, expr.column_name)
        policy_sql = self.format_identifier(expr.policy_name)
        sql = f"ALTER TABLE {table_sql} MODIFY COLUMN {col_sql} SET MASKING POLICY {policy_sql}"
        if expr.using_columns is not None:
            using = ", ".join(self.format_identifier(c) for c in expr.using_columns)
            sql += f" USING ({using})"
        if expr.force:
            sql += " FORCE"
        return sql, ()

    def format_unset_masking_policy_statement(
        self, expr: "SnowflakeUnsetMaskingPolicyStatement"
    ) -> Tuple[str, tuple]:
        self.validate_policy_tag_gate()
        table_sql, col_sql = self._format_table_and_column(expr.table, expr.column_name)
        return f"ALTER TABLE {table_sql} MODIFY COLUMN {col_sql} UNSET MASKING POLICY", ()

    def format_add_row_access_policy_statement(
        self, expr: "SnowflakeAddRowAccessPolicyStatement"
    ) -> Tuple[str, tuple]:
        self.validate_policy_tag_gate()
        table_sql, _ = expr.table.to_sql()
        policy_sql = self.format_identifier(expr.policy_name)
        cols = ", ".join(self.format_identifier(c) for c in expr.on_columns)
        return f"ALTER TABLE {table_sql} ADD ROW ACCESS POLICY {policy_sql} ON ({cols})", ()

    def format_drop_row_access_policy_statement(
        self, expr: "SnowflakeDropRowAccessPolicyStatement"
    ) -> Tuple[str, tuple]:
        self.validate_policy_tag_gate()
        table_sql, _ = expr.table.to_sql()
        policy_sql = self.format_identifier(expr.policy_name)
        return f"ALTER TABLE {table_sql} DROP ROW ACCESS POLICY {policy_sql}", ()

    def format_drop_all_row_access_policies_statement(
        self, expr: "SnowflakeDropAllRowAccessPoliciesStatement"
    ) -> Tuple[str, tuple]:
        self.validate_policy_tag_gate()
        table_sql, _ = expr.table.to_sql()
        return f"ALTER TABLE {table_sql} DROP ALL ROW ACCESS POLICIES", ()
