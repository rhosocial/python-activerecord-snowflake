# src/rhosocial/activerecord/backend/impl/snowflake/mixins/lateral_join.py
"""Snowflake lateral-join capability, in the domain that owns it.

``supports_lateral_join`` used to live in the catch-all capability mixin, next
to CTE, window, MERGE and EXPLAIN answers. A lateral question is a join
question: the probe belongs beside the join domain, and the gate that refuses
the feature when it is unavailable belongs with the probe -- the shared
``LateralJoinMixin`` raises from its own gate, and a backend that answers the
probe elsewhere leaves the two in different files.

The lateral source itself is a plain row source: ``LATERAL (SELECT ...) AS
alias`` renders through the shared formatter, and the join around it is carried
by the join clause.
"""


class SnowflakeLateralJoinMixin:
    """Snowflake LATERAL derived-table support."""

    #: The group is addressed by the capability the probe names.
    __capability_group__ = "lateral_join"
    #: The group's master gate is the probe whose name spells the group.
    __capability_gate__ = True

    def supports_lateral_join(self) -> bool:
        """Snowflake allows ``LATERAL`` before a derived table in ``FROM``."""
        return True

    def validate_lateral_join_gate(self, expr: object) -> bool:
        """One check: LATERAL is available. Returns True or raises."""
        from rhosocial.activerecord.backend.dialect.exceptions import (
            UnsupportedFeatureError,
        )

        if not self.supports_lateral_join():
            raise UnsupportedFeatureError(
                self.name,  # type: ignore[attr-defined]
                "LATERAL join",
                "Restructure the query with a plain subquery or a CTE instead.",
            )
        return True


__all__ = ["SnowflakeLateralJoinMixin"]
