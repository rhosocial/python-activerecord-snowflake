# tests/rhosocial/activerecord_snowflake_test/feature/backend/extensions/test_policy_tag_ddl.py
"""Tests for Snowflake governance policy/tag DDL statements.

Pure construction/formatting tests - no real Snowflake instance required.
"""

import pytest

from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.impl.snowflake.dialect import SnowflakeDialect
from rhosocial.activerecord.backend.impl.snowflake.expression import (
    SnowflakeAddRowAccessPolicyStatement,
    SnowflakeDropAllRowAccessPoliciesStatement,
    SnowflakeDropRowAccessPolicyStatement,
    SnowflakeSetColumnTagStatement,
    SnowflakeSetMaskingPolicyStatement,
    SnowflakeUnsetColumnTagStatement,
    SnowflakeUnsetMaskingPolicyStatement,
)
from rhosocial.activerecord.backend.impl.snowflake.protocols import (
    SnowflakePolicyTagSupport,
)


@pytest.fixture
def dialect():
    return SnowflakeDialect(version=(8, 0, 0))


@pytest.fixture
def table(dialect):
    return Table(dialect, "users")


class TestSnowflakePolicyTagProtocol:
    def test_dialect_is_policy_tag_support(self, dialect):
        assert isinstance(dialect, SnowflakePolicyTagSupport)

    def test_supports_policy_tag_ddl(self, dialect):
        assert dialect.supports_policy_tag_ddl() is True


class TestSnowflakeColumnTagDDL:
    def test_set_column_tag(self, dialect, table):
        stmt = SnowflakeSetColumnTagStatement(
            dialect, table, "email", {"pii": "true", "owner": "sec"}
        )
        sql, params = stmt.to_sql()
        assert sql == (
            'ALTER TABLE "users" MODIFY COLUMN "email" SET TAG '
            "\"pii\" = 'true', \"owner\" = 'sec'"
        )
        assert params == ()

    def test_set_column_tag_escapes_value(self, dialect, table):
        stmt = SnowflakeSetColumnTagStatement(dialect, table, "email", {"note": "o'hara"})
        sql, _ = stmt.to_sql()
        assert "o''hara" in sql

    def test_unset_column_tag(self, dialect, table):
        stmt = SnowflakeUnsetColumnTagStatement(dialect, table, "email", ["pii", "owner"])
        sql, params = stmt.to_sql()
        assert sql == 'ALTER TABLE "users" MODIFY COLUMN "email" UNSET TAG "pii", "owner"'
        assert params == ()

    def test_set_column_tag_requires_tags(self, dialect, table):
        with pytest.raises(ValueError):
            SnowflakeSetColumnTagStatement(dialect, table, "email", {})

    def test_unset_column_tag_requires_names(self, dialect, table):
        with pytest.raises(ValueError):
            SnowflakeUnsetColumnTagStatement(dialect, table, "email", [])


class TestSnowflakeMaskingPolicyDDL:
    def test_set_masking_policy(self, dialect, table):
        stmt = SnowflakeSetMaskingPolicyStatement(dialect, table, "ssn", "mask_ssn")
        sql, params = stmt.to_sql()
        assert sql == (
            'ALTER TABLE "users" MODIFY COLUMN "ssn" '
            'SET MASKING POLICY "mask_ssn"'
        )
        assert params == ()

    def test_set_masking_policy_using_and_force(self, dialect, table):
        stmt = SnowflakeSetMaskingPolicyStatement(
            dialect,
            table,
            "ssn",
            "mask_ssn",
            using_columns=["ssn", "role"],
            force=True,
        )
        sql, params = stmt.to_sql()
        assert sql == (
            'ALTER TABLE "users" MODIFY COLUMN "ssn" '
            'SET MASKING POLICY "mask_ssn" USING ("ssn", "role") FORCE'
        )
        assert params == ()

    def test_unset_masking_policy(self, dialect, table):
        stmt = SnowflakeUnsetMaskingPolicyStatement(dialect, table, "ssn")
        sql, params = stmt.to_sql()
        assert sql == 'ALTER TABLE "users" MODIFY COLUMN "ssn" UNSET MASKING POLICY'
        assert params == ()

    def test_set_masking_policy_rejects_empty_using(self, dialect, table):
        with pytest.raises(ValueError):
            SnowflakeSetMaskingPolicyStatement(
                dialect, table, "ssn", "mask_ssn", using_columns=[]
            )


class TestSnowflakeRowAccessPolicyDDL:
    def test_add_row_access_policy(self, dialect, table):
        stmt = SnowflakeAddRowAccessPolicyStatement(dialect, table, "rap_users", ["dept", "role"])
        sql, params = stmt.to_sql()
        assert sql == (
            'ALTER TABLE "users" ADD ROW ACCESS POLICY "rap_users" ON ("dept", "role")'
        )
        assert params == ()

    def test_drop_row_access_policy(self, dialect, table):
        stmt = SnowflakeDropRowAccessPolicyStatement(dialect, table, "rap_users")
        sql, params = stmt.to_sql()
        assert sql == 'ALTER TABLE "users" DROP ROW ACCESS POLICY "rap_users"'
        assert params == ()

    def test_drop_all_row_access_policies(self, dialect, table):
        stmt = SnowflakeDropAllRowAccessPoliciesStatement(dialect, table)
        sql, params = stmt.to_sql()
        assert sql == 'ALTER TABLE "users" DROP ALL ROW ACCESS POLICIES'
        assert params == ()

    def test_add_row_access_policy_requires_columns(self, dialect, table):
        with pytest.raises(ValueError):
            SnowflakeAddRowAccessPolicyStatement(dialect, table, "rap_users", [])
