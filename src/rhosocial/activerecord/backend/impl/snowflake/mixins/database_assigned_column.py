# src/rhosocial/activerecord/backend/impl/snowflake/mixins/database_assigned_column.py
"""Snowflake database-assigned integer columns.

Core spells this domain ``database_assigned_column`` -- the
``DatabaseAssignedColumnSupport`` protocol and ``DatabaseAssignedColumnMixin``
both live under that leaf -- so this module is the Snowflake answer to it and
``group_for_provider`` derives ``snowflake:database_assigned_column`` from it.
"""


class SnowflakeDatabaseAssignedColumnMixin:
    """Whether an integer column's value can be assigned by the database."""

    def supports_database_assigned_integer_column(self) -> bool:
        """Snowflake assigns the value through its ``IDENTITY`` column property.

        The ``AUTOINCREMENT`` / ``IDENTITY`` property supplies the next value
        when the column is omitted on INSERT; Snowflake's identity probe already
        answers ``True`` as a policy choice.
        """
        return True


__all__ = ["SnowflakeDatabaseAssignedColumnMixin"]
