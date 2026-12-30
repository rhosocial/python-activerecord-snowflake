# src/rhosocial/activerecord/backend/impl/snowflake/mixins/merge.py
"""Snowflake's MERGE domain.

Snowflake has no INSERT conflict clause; upsert is expressed through
``MERGE INTO``. The statement is the shared ``MergeStatement`` node and the
shared formatter renders it: Snowflake's branches are ``WHEN MATCHED [AND
condition] THEN UPDATE SET ... | DELETE`` and ``WHEN NOT MATCHED [AND
condition] THEN INSERT ...`` -- no ``BY TARGET`` / ``BY SOURCE`` qualification
and no ``DO NOTHING`` action.
"""

from typing import TYPE_CHECKING

if TYPE_CHECKING:  # pragma: no cover
    from rhosocial.activerecord.backend.expression.statements import MergeStatement


class SnowflakeMergeMixin:
    """Snowflake's MERGE capability answers."""

    #: The group is addressed by the capability the probe names.
    __capability_group__ = "merge_statement"
    #: The group's master gate is the probe whose name spells the group.
    __capability_gate__ = True

    def supports_merge_statement(self) -> bool:
        """Snowflake supports MERGE INTO."""
        return True

    def validate_merge_statement_gate(self, expr: "MergeStatement") -> bool:
        """One check: Snowflake's MERGE is available. Returns True or raises."""
        from rhosocial.activerecord.backend.dialect.exceptions import (
            UnsupportedFeatureError,
        )

        if not self.supports_merge_statement():
            raise UnsupportedFeatureError(self.name, "MERGE statement")
        return True

    def supports_merge_do_nothing(self) -> bool:
        """False: Snowflake's WHEN branches act on every matched row."""
        return False

    def supports_merge_when_not_matched_by_source(self) -> bool:
        """False: Snowflake's MERGE has no BY SOURCE branch."""
        return False


__all__ = ["SnowflakeMergeMixin"]
