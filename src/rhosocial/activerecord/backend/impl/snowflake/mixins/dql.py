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

    def default_nulls_order(self, direction):
        """Snowflake defaults to NULLS LAST for ASC and NULLS FIRST for DESC.

        ``DEFAULT_NULL_ORDERING`` can change this at session/account level; the
        dialect reports the documented default.
        """
        from rhosocial.activerecord.backend.expression.query_parts.query_parts import NullsOrder, SortDirection

        direction = SortDirection(direction) if isinstance(direction, str) else direction
        return NullsOrder.FIRST if direction == SortDirection.DESC else NullsOrder.LAST


__all__ = ['SnowflakeDQLMixin']
