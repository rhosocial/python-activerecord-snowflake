# src/rhosocial/activerecord/backend/impl/snowflake/mixins/dql.py
"""Snowflake DQL support mixin."""


class SnowflakeDQLMixin:
    """Snowflake DQL (Data Query Language) support."""

    def supports_having_without_group_by(self) -> bool:
        """Snowflake HAVING is documented as filtering rows produced by GROUP BY.

        The official syntax and usage notes bind HAVING to GROUP BY and do not
        document the implicit-single-group (HAVING without GROUP BY) case, so
        refuse until a real-server confirmation proves the shape is accepted.
        """
        return False
    # Ungated: each member names its own independent probe (or is only a spelling).
    __capability_gate__ = False

    def supports_offset_without_limit(self) -> bool:
        """Snowflake supports OFFSET without LIMIT."""
        return True

    def supports_fetch_with_ties(self) -> bool:
        """Snowflake does not support FETCH ... WITH TIES."""
        return False

    def supports_nulls_first_last(self) -> bool:
        """Snowflake supports explicit NULLS FIRST / NULLS LAST ordering."""
        return True


__all__ = ['SnowflakeDQLMixin']
