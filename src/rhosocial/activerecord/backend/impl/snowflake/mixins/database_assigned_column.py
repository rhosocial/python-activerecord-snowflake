# src/rhosocial/activerecord/backend/impl/snowflake/mixins/database_assigned_column.py
"""Snowflake database-assigned integer columns.

Core addresses this domain ``database_assigned_integer_column`` (the group id
the probe spells), so this module declares the same group id instead of letting
the module leaf derive a second address.
"""

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError


class SnowflakeDatabaseAssignedColumnMixin:
    """Whether an integer column's value can be assigned by the database."""

    #: The group is addressed by the name the probe spells.
    __capability_group__ = "database_assigned_integer_column"
    #: The group's master gate is the probe whose name spells the group.
    __capability_gate__ = True

    def supports_database_assigned_integer_column(self) -> bool:
        """Snowflake assigns the value through its ``IDENTITY`` column property.

        The ``AUTOINCREMENT`` / ``IDENTITY`` property supplies the next value
        when the column is omitted on INSERT; Snowflake's identity probe already
        answers ``True`` as a policy choice.
        """
        return True

    def validate_database_assigned_integer_column_gate(self, expr: object) -> bool:
        """One check: the engine assigns the integer column's value."""
        if not self.supports_database_assigned_integer_column():
            raise UnsupportedFeatureError(self.name, "database-assigned integer column")
        return True


__all__ = ["SnowflakeDatabaseAssignedColumnMixin"]
