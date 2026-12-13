# src/rhosocial/activerecord/backend/impl/snowflake/mixins/array.py
"""SnowflakeArrayMixin — ARRAY type support."""


class SnowflakeArrayMixin:
    """Mixin for Snowflake ARRAY type support."""
    # Ungated: each member names its own independent probe (or is only a spelling).
    __capability_gate__ = False

    def supports_array_type(self) -> bool:
        """Snowflake supports ARRAY type."""
        return True
