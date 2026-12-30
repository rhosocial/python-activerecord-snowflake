# src/rhosocial/activerecord/backend/impl/snowflake/mixins/ddl_database.py
"""Snowflake database DDL mixin."""
from __future__ import annotations

from typing import Tuple, TYPE_CHECKING

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError
from rhosocial.activerecord.backend.expression.objects import Database

from ..expression.statements.database import SnowflakeCreateDatabaseExpression

if TYPE_CHECKING:
    from rhosocial.activerecord.backend.expression.statements import (
        AlterDatabaseStatement,
        CreateDatabaseStatement,
        DropDatabaseStatement,
    )


class SnowflakeDatabaseMixin:
    """Snowflake database DDL support.

    Snowflake has rich database support including CLONE, TRANSIENT,
    MANAGED ACCESS, REPLICATION, FAILOVER, and more.
    """
    # Container: a statement / type aggregation, not one capability question.
    __capability_kind__ = "container"

    def supports_database(self) -> bool:
        return True

    def supports_create_database(self) -> bool:
        return True

    def supports_drop_database(self) -> bool:
        return True

    def supports_alter_database(self) -> bool:
        return True

    def supports_database_if_not_exists(self) -> bool:
        return True

    def supports_database_if_exists(self) -> bool:
        return True

    def supports_database_or_replace(self) -> bool:
        """Snowflake supports CREATE OR REPLACE DATABASE."""
        return True

    def supports_database_comment(self) -> bool:
        """Snowflake supports COMMENT for databases."""
        return True

    # The remaining CREATE DATABASE clause switches. Snowflake composes neither
    # the generic ``DatabaseMixin`` nor its default-False probes, so each one
    # Snowflake has no syntax for is declared here. They matter: the generic
    # formatter reads them before deciding a clause is emit-able, and a probe
    # that does not exist reads as "not implemented" rather than "no".
    def supports_database_owner(self) -> bool:
        """Snowflake CREATE DATABASE has no OWNER / AUTHORIZATION clause."""
        return False

    def supports_database_encoding(self) -> bool:
        """Snowflake CREATE DATABASE has no ENCODING clause."""
        return False

    def supports_database_collation(self) -> bool:
        """Snowflake CREATE DATABASE has no COLLATE clause."""
        return False

    def supports_database_tablespace(self) -> bool:
        """Snowflake has no tablespaces."""
        return False

    def supports_database_template(self) -> bool:
        """Snowflake CREATE DATABASE has no TEMPLATE clause."""
        return False

    def supports_database_connection_limit(self) -> bool:
        """Snowflake CREATE DATABASE has no CONNECTION LIMIT clause."""
        return False

    def supports_undrop_database(self) -> bool:
        """Snowflake supports UNDROP DATABASE."""
        return True

    def supports_database_force_drop(self) -> bool:
        """Snowflake supports DROP DATABASE ... FORCE."""
        return True

    # One-check validators, in the same order/signature as core's DDL mixins.
    # Snowflake composes its own database mixin rather than core's, so it must
    # answer these public checks itself for the statement protocols to match.
    def validate_create_database_supported(self, expr: "CreateDatabaseStatement") -> bool:
        """One check: CREATE DATABASE is supported. Returns True or raises."""
        if not self.supports_create_database():
            raise UnsupportedFeatureError(
                self.name, "CREATE DATABASE",
                f"{self.name} does not support CREATE DATABASE."
            )
        return True

    def validate_create_database_if_not_exists_supported(self, expr: "CreateDatabaseStatement") -> bool:
        """One check: CREATE DATABASE IF NOT EXISTS is supported. Returns True or raises."""
        if expr.if_not_exists and not self.supports_database_if_not_exists():
            raise UnsupportedFeatureError(
                self.name, "CREATE DATABASE IF NOT EXISTS",
                f"{self.name} does not support CREATE DATABASE IF NOT EXISTS."
            )
        return True

    def validate_create_database_or_replace_supported(self, expr: "CreateDatabaseStatement") -> bool:
        """One check: CREATE OR REPLACE DATABASE is supported. Returns True or raises."""
        if expr.or_replace and not self.supports_database_or_replace():
            raise UnsupportedFeatureError(
                self.name, "CREATE OR REPLACE DATABASE",
                f"{self.name} does not support CREATE OR REPLACE DATABASE."
            )
        return True

    def validate_create_database_owner_supported(self, expr: "CreateDatabaseStatement") -> bool:
        """One check: the OWNER clause is supported. Returns True or raises."""
        if expr.owner and not self.supports_database_owner():
            raise UnsupportedFeatureError(
                self.name, "CREATE DATABASE OWNER",
                f"{self.name} does not support OWNER clause for CREATE DATABASE."
            )
        return True

    def validate_create_database_encoding_supported(self, expr: "CreateDatabaseStatement") -> bool:
        """One check: the ENCODING clause is supported. Returns True or raises."""
        if expr.encoding and not self.supports_database_encoding():
            raise UnsupportedFeatureError(
                self.name, "CREATE DATABASE ENCODING",
                f"{self.name} does not support ENCODING clause for CREATE DATABASE."
            )
        return True

    def validate_create_database_collation_supported(self, expr: "CreateDatabaseStatement") -> bool:
        """One check: the COLLATION clause is supported. Returns True or raises."""
        if expr.collation and not self.supports_database_collation():
            raise UnsupportedFeatureError(
                self.name, "CREATE DATABASE COLLATION",
                f"{self.name} does not support COLLATION clause for CREATE DATABASE."
            )
        return True

    def validate_create_database_comment_supported(self, expr: "CreateDatabaseStatement") -> bool:
        """One check: the COMMENT clause is supported. Returns True or raises."""
        if expr.comment and not self.supports_database_comment():
            raise UnsupportedFeatureError(
                self.name, "CREATE DATABASE COMMENT",
                f"{self.name} does not support COMMENT clause for CREATE DATABASE."
            )
        return True

    def validate_create_database_tablespace_supported(self, expr: "CreateDatabaseStatement") -> bool:
        """One check: the TABLESPACE clause is supported. Returns True or raises."""
        if expr.tablespace and not self.supports_database_tablespace():
            raise UnsupportedFeatureError(
                self.name, "CREATE DATABASE TABLESPACE",
                f"{self.name} does not support TABLESPACE clause for CREATE DATABASE."
            )
        return True

    def validate_create_database_template_supported(self, expr: "CreateDatabaseStatement") -> bool:
        """One check: the TEMPLATE clause is supported. Returns True or raises."""
        if expr.template and not self.supports_database_template():
            raise UnsupportedFeatureError(
                self.name, "CREATE DATABASE TEMPLATE",
                f"{self.name} does not support TEMPLATE clause for CREATE DATABASE."
            )
        return True

    def validate_create_database_connection_limit_supported(self, expr: "CreateDatabaseStatement") -> bool:
        """One check: the CONNECTION LIMIT clause is supported. Returns True or raises."""
        if expr.connection_limit is not None and not self.supports_database_connection_limit():
            raise UnsupportedFeatureError(
                self.name, "CREATE DATABASE CONNECTION LIMIT",
                f"{self.name} does not support CONNECTION LIMIT clause for CREATE DATABASE."
            )
        return True

    def validate_alter_database_supported(self, expr: "AlterDatabaseStatement") -> bool:
        """One check: ALTER DATABASE is supported. Returns True or raises."""
        if not self.supports_alter_database():
            raise UnsupportedFeatureError(
                self.name, "ALTER DATABASE",
                f"{self.name} does not support ALTER DATABASE."
            )
        return True

    def validate_drop_database_supported(self, expr: "DropDatabaseStatement") -> bool:
        """One check: DROP DATABASE is supported. Returns True or raises."""
        if not self.supports_drop_database():
            raise UnsupportedFeatureError(
                self.name, "DROP DATABASE",
                f"{self.name} does not support DROP DATABASE."
            )
        return True

    def validate_drop_database_if_exists_supported(self, expr: "DropDatabaseStatement") -> bool:
        """One check: DROP DATABASE IF EXISTS is supported. Returns True or raises."""
        if expr.if_exists and not self.supports_database_if_exists():
            raise UnsupportedFeatureError(
                self.name, "DROP DATABASE IF EXISTS",
                f"{self.name} does not support DROP DATABASE IF EXISTS."
            )
        return True

    def validate_drop_database_force_supported(self, expr: "DropDatabaseStatement") -> bool:
        """One check: FORCE for DROP DATABASE is supported. Returns True or raises."""
        if expr.force and not self.supports_database_force_drop():
            raise UnsupportedFeatureError(
                self.name, "DROP DATABASE FORCE",
                f"{self.name} does not support FORCE for DROP DATABASE."
            )
        return True

    def format_create_database_statement(
        self, expr: CreateDatabaseStatement
    ) -> Tuple[str, tuple]:
        # The object-kind check belongs to the formatter that consumes the
        # object, not to the constructor. An object carries its own
        # ``format_method``, so handing this statement a Table would format
        # ``CREATE DATABASE "users"`` -- well-formed SQL naming a table -- and
        # the wrong kind would be indistinguishable from the right one.
        if not isinstance(expr.database, Database):
            raise TypeError(
                f"{type(expr).__name__}.database must be a Database, "
                f"got {type(expr.database).__name__}"
            )
        parts = ["CREATE"]
        if expr.or_replace:
            parts.append("OR REPLACE")
        # ``TRANSIENT`` and ``CLONE`` are Snowflake's own grammar; the core
        # statement documents that they live on this backend's subclass, so
        # the subclass is asked by name rather than probed for.
        if isinstance(expr, SnowflakeCreateDatabaseExpression) and expr.transient:
            parts.append("TRANSIENT")
        parts.append("DATABASE")
        if expr.if_not_exists:
            parts.append("IF NOT EXISTS")
        parts.append(expr.database.to_sql()[0])
        if isinstance(expr, SnowflakeCreateDatabaseExpression) and expr.clone:
            parts.append(f"CLONE {self.format_identifier(expr.clone)}")
        if expr.comment:
            escaped_comment = self.escape_sql_string(expr.comment)
            parts.append(f"COMMENT = '{escaped_comment}'")
        return " ".join(parts), ()

    def format_drop_database_statement(
        self, expr: DropDatabaseStatement
    ) -> Tuple[str, tuple]:
        if not isinstance(expr.database, Database):
            raise TypeError(
                f"{type(expr).__name__}.database must be a Database, "
                f"got {type(expr.database).__name__}"
            )
        parts = ["DROP DATABASE"]
        if expr.if_exists:
            parts.append("IF EXISTS")
        parts.append(expr.database.to_sql()[0])
        return " ".join(parts), ()

    def format_alter_database_statement(
        self, expr: AlterDatabaseStatement
    ) -> Tuple[str, tuple]:
        from rhosocial.activerecord.backend.expression.statements import AlterDatabaseAction
        if not isinstance(expr.database, Database):
            raise TypeError(
                f"{type(expr).__name__}.database must be a Database, "
                f"got {type(expr.database).__name__}"
            )
        parts = ["ALTER DATABASE"]
        if expr.if_exists:
            parts.append("IF EXISTS")
        parts.append(expr.database.to_sql()[0])
        if expr.action == AlterDatabaseAction.RENAME_TO:
            parts.append(f"RENAME TO {self.format_identifier(expr.target)}")
        elif expr.action == AlterDatabaseAction.SWAP_WITH:
            parts.append(f"SWAP WITH {self.format_identifier(expr.target)}")
        elif expr.action == AlterDatabaseAction.SET_PROPERTY:
            props = ", ".join(f"{k} = '{v}'" for k, v in expr.properties.items())
            parts.append(f"SET {props}")
        elif expr.action == AlterDatabaseAction.UNSET_PROPERTY:
            props = ", ".join(expr.properties.keys())
            parts.append(f"UNSET {props}")
        elif expr.action == AlterDatabaseAction.ENABLE_REPLICATION:
            parts.append("ENABLE REPLICATION")
        elif expr.action == AlterDatabaseAction.DISABLE_REPLICATION:
            parts.append("DISABLE REPLICATION")
        elif expr.action == AlterDatabaseAction.ENABLE_FAILOVER:
            parts.append("ENABLE FAILOVER")
        elif expr.action == AlterDatabaseAction.DISABLE_FAILOVER:
            parts.append("DISABLE FAILOVER")
        return " ".join(parts), ()


__all__ = ['SnowflakeDatabaseMixin']
