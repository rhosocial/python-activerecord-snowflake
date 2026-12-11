# src/rhosocial/activerecord/backend/impl/snowflake/cli/explain.py
"""explain subcommand - Snowflake adapter for the shared backend CLI.

The shared ``rhosocial.activerecord.backend.cli.explain`` owns the command,
input modes, explainability checks and exit codes. This module supplies the
Snowflake connection flags and backend factories. Snowflake's async backend
wraps the synchronous connector in an executor, so the adapter deliberately
omits ``run_coroutine``.
"""

from __future__ import annotations

import argparse
from typing import Any

from rhosocial.activerecord.backend.cli import explain as explain_cli
from rhosocial.activerecord.backend.impl.snowflake.backend import SnowflakeBackend
from rhosocial.activerecord.backend.impl.snowflake.backend.async_backend import (
    AsyncSnowflakeBackend,
)

from .connection import add_connection_args, resolve_connection_config_from_args

__all__ = ["SnowflakeExplainCliAdapter", "create_parser", "handle"]


class SnowflakeExplainCliAdapter:
    """Snowflake's half of the shared explain command."""

    def add_connection_args(self, parser: argparse.ArgumentParser) -> None:
        """Add the Snowflake connection flags to *parser*."""
        add_connection_args(parser)

    def open_sync_backend(self, args: argparse.Namespace) -> Any:
        """Return an unconnected Snowflake backend for *args*."""
        return SnowflakeBackend(
            connection_config=resolve_connection_config_from_args(args)
        )

    def open_async_backend(self, args: argparse.Namespace) -> Any:
        """Return an unconnected asynchronous Snowflake backend for *args*."""
        return AsyncSnowflakeBackend(
            connection_config=resolve_connection_config_from_args(args)
        )


_ADAPTER = SnowflakeExplainCliAdapter()


def create_parser(subparsers):
    """Register the shared ``explain`` command with the Snowflake adapter."""
    return explain_cli.register(subparsers, _ADAPTER)


def handle(args):
    """Run one ``explain`` command and translate its exit code to the shell."""
    explain_cli.run_or_exit(args, _ADAPTER)
