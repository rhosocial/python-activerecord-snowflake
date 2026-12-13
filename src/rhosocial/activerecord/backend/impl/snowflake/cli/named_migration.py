# src/rhosocial/activerecord/backend/impl/snowflake/cli/named_migration.py
"""named-migration subcommand — Snowflake adapter for the shared CLI helper."""

from __future__ import annotations

from rhosocial.activerecord.backend.impl.snowflake.backend import SnowflakeBackend
from rhosocial.activerecord.backend.impl.snowflake.backend.async_backend import (
    AsyncSnowflakeBackend,
)

from .connection import create_connection_parent_parser, resolve_connection_config_from_args
from .output import create_provider


def create_parser(subparsers):
    """Create the named-migration subcommand parser.

    Provides connection and output arguments via a parent parser.
    """
    from rhosocial.activerecord.backend.migration.cli import create_named_migration_parser

    local_parent = create_connection_parent_parser()
    nm_epilog = """Examples:
  # Apply a migration
  %(prog)s myapp.migrations.v001.CreateUsersTable --account myaccount --database mydb --direction up

  # Rollback
  %(prog)s myapp.migrations.v001.CreateUsersTable --account myaccount --database mydb --direction down

  # Apply with record store
  %(prog)s myapp.migrations.v001.CreateUsersTable --account myaccount --database mydb --record-store ./migrations.json

  # Dry-run
  %(prog)s myapp.migrations.v001.CreateUsersTable --account myaccount --database mydb --direction up --dry-run

  # Apply asynchronously
  %(prog)s myapp.migrations.v001.CreateUsersTable --account myaccount --database mydb --direction up --async

  # Apply asynchronously (legacy spelling)
  %(prog)s myapp.migrations.v001.CreateUsersTable --account myaccount --database mydb --direction up --use-async

  # List available migrations
  %(prog)s myapp.migrations --list

  # Describe a migration
  %(prog)s myapp.migrations.v001.CreateUsersTable --describe
"""
    return create_named_migration_parser(subparsers, local_parent, epilog=nm_epilog)


def handle(args):
    """Handle the named-migration subcommand."""
    from rhosocial.activerecord.backend.migration.cli import handle_named_migration as handle_nm

    provider = create_provider(args.output, ascii_borders=args.rich_ascii)

    backend = None

    def backend_factory():
        nonlocal backend
        config = resolve_connection_config_from_args(args)
        backend = SnowflakeBackend(connection_config=config)
        backend.connect()
        backend.introspect_and_adapt()
        return backend

    def disconnect():
        if backend and getattr(backend, "_connection", None):
            backend.disconnect()

    is_async = getattr(args, "is_async", False)
    if is_async:
        async_backend = None

        def backend_async_factory():
            nonlocal async_backend
            config = resolve_connection_config_from_args(args)
            # The shared async handler connects the backend itself.
            async_backend = AsyncSnowflakeBackend(connection_config=config)
            return async_backend

        async def disconnect_async(target=None):
            chosen = target if target is not None else async_backend
            if chosen and getattr(chosen, "_connection", None):
                await chosen.disconnect()

        handle_nm(
            args,
            provider,
            backend_factory=backend_factory,
            disconnect=disconnect,
            backend_async_factory=backend_async_factory,
            disconnect_async=disconnect_async,
        )
        return

    handle_nm(
        args,
        provider,
        backend_factory=backend_factory,
        disconnect=disconnect,
    )
