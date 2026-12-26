# tests/rhosocial/activerecord_snowflake_test/feature/backend/extensions/test_ddl_migration_surface_exports.py
"""Migration/recovery DDL surface export checks."""

from rhosocial.activerecord.backend.impl.snowflake.expression import ddl


def test_migration_surface_exports_recovery_undrop():
    # UNDROP is recovery DDL (restores dropped objects within retention window).
    assert ddl.SnowflakeUndropStatement.__name__ == "SnowflakeUndropStatement"
    assert ddl.SnowflakeUndropObjectType.__name__ == "SnowflakeUndropObjectType"


def test_migration_surface_exports_governance_policy_statements():
    names = [
        "SnowflakeSetColumnTagStatement",
        "SnowflakeUnsetColumnTagStatement",
        "SnowflakeSetMaskingPolicyStatement",
        "SnowflakeUnsetMaskingPolicyStatement",
        "SnowflakeAddRowAccessPolicyStatement",
        "SnowflakeDropRowAccessPolicyStatement",
        "SnowflakeDropAllRowAccessPoliciesStatement",
    ]
    for name in names:
        assert getattr(ddl, name).__name__ == name
