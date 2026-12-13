# src/rhosocial/activerecord/backend/impl/snowflake/cli/status.py
"""status subcommand - Display Snowflake server status.

The five views are the five questions the shared status introspector answers:
the whole overview, account parameters, warehouse compute, storage and the
visible databases. ``all`` is a nested document, so csv/tsv fall back to JSON;
the other four are flat record sets and render through the selected provider.

The statements behind them are reviewed against Snowflake's documentation and
have not been run against a real account -- this repository has none. See
``introspection/status_introspector.py`` for the per-statement citations.
"""

import argparse
import asyncio
import json
import sys
from dataclasses import asdict, is_dataclass
from enum import Enum
from typing import Any, List

from rhosocial.activerecord.backend.errors import ConnectionError, QueryError
from rhosocial.activerecord.backend.introspection.status import StatusCategory

from rhosocial.activerecord.backend.impl.snowflake.backend import SnowflakeBackend
from rhosocial.activerecord.backend.impl.snowflake.backend.async_backend import (
    AsyncSnowflakeBackend,
)

from .connection import add_connection_args, resolve_connection_config_from_args
from .output import OUTPUT_CHOICES, RICH_AVAILABLE, create_provider

STATUS_TYPES = ["all", "config", "performance", "storage", "databases"]


def create_parser(subparsers):
    """Create the status subcommand parser."""
    parser = subparsers.add_parser(
        "status",
        help="Display server status overview",
        epilog="""Examples:
  # Show the complete overview
  %(prog)s all --account myaccount --database mydb

  # Account parameters from SHOW PARAMETERS IN ACCOUNT
  %(prog)s config --account myaccount

  # Warehouse state, size and cluster range from SHOW WAREHOUSES
  %(prog)s performance --account myaccount

  # Active bytes in the current database
  %(prog)s storage --account myaccount --database mydb

  # Databases visible to the role
  %(prog)s databases --account myaccount

  # Output as JSON
  %(prog)s all --account myaccount -o json

The SQL is reviewed against the vendor documentation; it has not been run
against a real Snowflake account.
""",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    parser.add_argument(
        "-o",
        "--output",
        choices=OUTPUT_CHOICES,
        default="table",
        help="Output format (default: table)",
    )

    add_connection_args(parser)

    parser.add_argument(
        "-v",
        "--verbose",
        action="count",
        default=0,
        help="Increase verbosity for additional columns.",
    )

    parser.add_argument(
        "--rich-ascii",
        action="store_true",
        help="Use ASCII characters for rich table borders.",
    )

    parser.add_argument(
        "type",
        nargs="?",
        default="all",
        choices=STATUS_TYPES,
        help="Status type: all (default), config, performance, storage, databases",
    )

    return parser


def handle(args):
    """Handle the status subcommand."""
    provider = create_provider(args.output, ascii_borders=args.rich_ascii)
    config = resolve_connection_config_from_args(args)

    if getattr(args, "is_async", False):
        backend = AsyncSnowflakeBackend(connection_config=config)
        asyncio.run(_handle_status_async(args, backend, provider))
    else:
        backend = SnowflakeBackend(connection_config=config)
        _handle_status_sync(args, backend, provider)


def _handle_status_sync(args, backend, provider):
    """Handle the status subcommand synchronously."""
    try:
        backend.connect()
        status_introspector = backend.introspector.status
        status_type = args.type

        if status_type == "all":
            status = status_introspector.get_overview()
            # 'all' is a nested document; csv/tsv cannot carry it, so they
            # fall back to json rather than flattening the shape.
            effective_output = args.output
            if effective_output in ("csv", "tsv"):
                effective_output = "json"

            if effective_output == "json" or not RICH_AVAILABLE:
                print(json.dumps(status.to_dict(), indent=2))
            else:
                _display_status_rich(status, args.verbose)
        elif status_type == "config":
            config_items = status_introspector.list_configuration(StatusCategory.CONFIGURATION)
            data = [_serialize_for_output(item) for item in config_items]
            provider.display_results(data, title="Configuration")
        elif status_type == "performance":
            # Warehouses are the performance family on this engine, so the
            # performance view asks for them through their own method instead
            # of filtering the configuration list (which holds no warehouse).
            perf_items = status_introspector.list_performance_metrics(StatusCategory.PERFORMANCE)
            data = [_serialize_for_output(item) for item in perf_items]
            provider.display_results(data, title="Performance")
        elif status_type == "storage":
            storage_info = status_introspector.get_storage_info()
            data = [_serialize_for_output(storage_info)]
            provider.display_results(data, title="Storage")
        elif status_type == "databases":
            databases = status_introspector.list_databases()
            data = [_serialize_for_output(db) for db in databases]
            provider.display_results(data, title="Databases")

    except ConnectionError as e:
        provider.display_connection_error(e)
        sys.exit(1)
    except QueryError as e:
        provider.display_query_error(e)
        sys.exit(1)
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
    finally:
        if getattr(backend, "_connection", None):
            backend.disconnect()


async def _handle_status_async(args, backend, provider):
    """Handle the status subcommand asynchronously."""
    try:
        await backend.connect()
        status_introspector = backend.introspector.status
        status_type = args.type

        if status_type == "all":
            status = await status_introspector.get_overview()
            effective_output = args.output
            if effective_output in ("csv", "tsv"):
                effective_output = "json"

            if effective_output == "json" or not RICH_AVAILABLE:
                print(json.dumps(status.to_dict(), indent=2))
            else:
                _display_status_rich(status, args.verbose)
        elif status_type == "config":
            config_items = await status_introspector.list_configuration(
                StatusCategory.CONFIGURATION
            )
            data = [_serialize_for_output(item) for item in config_items]
            provider.display_results(data, title="Configuration")
        elif status_type == "performance":
            perf_items = await status_introspector.list_performance_metrics(
                StatusCategory.PERFORMANCE
            )
            data = [_serialize_for_output(item) for item in perf_items]
            provider.display_results(data, title="Performance")
        elif status_type == "storage":
            storage_info = await status_introspector.get_storage_info()
            data = [_serialize_for_output(storage_info)]
            provider.display_results(data, title="Storage")
        elif status_type == "databases":
            databases = await status_introspector.list_databases()
            data = [_serialize_for_output(db) for db in databases]
            provider.display_results(data, title="Databases")

    except ConnectionError as e:
        provider.display_connection_error(e)
        sys.exit(1)
    except QueryError as e:
        provider.display_query_error(e)
        sys.exit(1)
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
    finally:
        if getattr(backend, "_connection", None):
            await backend.disconnect()


# ---------------------------------------------------------------------------
# Internal helper functions
# ---------------------------------------------------------------------------


def _serialize_for_output(obj: Any) -> Any:
    """Serialize an object for JSON output, handling non-serializable values."""
    if obj is None:
        return None
    if hasattr(obj, "model_dump"):
        try:
            result = obj.model_dump(mode="json")
            return _serialize_for_output(result)
        except TypeError:
            result = obj.model_dump()
            return _serialize_for_output(result)
    if is_dataclass(obj) and not isinstance(obj, type):
        return {k: _serialize_for_output(v) for k, v in asdict(obj).items()}
    if isinstance(obj, Enum):
        return obj.value
    if isinstance(obj, dict):
        return {k: _serialize_for_output(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_serialize_for_output(item) for item in obj]
    if isinstance(obj, (str, int, float, bool)):
        return obj
    return str(obj)


def _format_size(size_bytes: int) -> str:
    """Format a byte count as a human-readable size."""
    units = ["B", "KB", "MB", "GB", "TB"]
    size = float(size_bytes)
    for unit in units:
        if size < 1024:
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} PB"


def _display_status_rich(status, verbose: int = 0):
    """Display the status overview with rich."""
    from rich.console import Console
    from rich.table import Table

    console = Console(force_terminal=True)

    console.print("\n[bold cyan]Snowflake Server Status[/bold cyan]\n")
    console.print(f"[bold]Version:[/bold] {status.server_version}")
    console.print(f"[bold]Vendor:[/bold] {status.server_vendor}")

    session = getattr(status, "session", None)
    if session is not None:
        if session.user:
            console.print(f"[bold]User:[/bold] {session.user}")
        if session.database:
            console.print(f"[bold]Database:[/bold] {session.database}")
        if session.schema:
            console.print(f"[bold]Schema:[/bold] {session.schema}")
        extra = getattr(session, "extra", {}) or {}
        if extra.get("role"):
            console.print(f"[bold]Role:[/bold] {extra['role']}")
        if extra.get("warehouse"):
            console.print(f"[bold]Warehouse:[/bold] {extra['warehouse']}")

    storage = getattr(status, "storage", None)
    if storage is not None and storage.total_size_bytes is not None:
        console.print(f"[bold]Active Storage:[/bold] {_format_size(storage.total_size_bytes)}")

    console.print()

    config_items = [
        item for item in status.configuration if item.category == StatusCategory.CONFIGURATION
    ]
    if config_items:
        console.print("[bold green]Configuration[/bold green]")
        config_table = Table(show_header=True, header_style="bold")
        config_table.add_column("Parameter")
        config_table.add_column("Value")
        if verbose >= 1:
            config_table.add_column("Level")
            config_table.add_column("Description")

        for item in config_items:
            row = [item.name, str(item.value)]
            if verbose >= 1:
                row.extend([item.extra.get("level") or "", item.description or ""])
            config_table.add_row(*row)

        console.print(config_table)
        console.print()

    perf_items = [
        item for item in status.performance if item.category == StatusCategory.PERFORMANCE
    ]
    if perf_items:
        console.print("[bold green]Performance[/bold green]")
        perf_table = Table(show_header=True, header_style="bold")
        perf_table.add_column("Warehouse")
        perf_table.add_column("State")
        if verbose >= 1:
            perf_table.add_column("Size")
            perf_table.add_column("Clusters")
            perf_table.add_column("Auto-suspend")

        for item in perf_items:
            row = [item.name, str(item.value)]
            if verbose >= 1:
                clusters = (
                    f"{item.extra.get('min_cluster_count', '?')}-"
                    f"{item.extra.get('max_cluster_count', '?')}"
                )
                auto_suspend = item.extra.get("auto_suspend")
                row.extend(
                    [
                        str(item.extra.get("size") or ""),
                        clusters,
                        "never" if auto_suspend is None else f"{auto_suspend}s",
                    ]
                )
            perf_table.add_row(*row)

        console.print(perf_table)
        console.print()

    if storage is not None and storage.total_size_bytes is not None:
        console.print("[bold green]Storage[/bold green]")
        storage_table = Table(show_header=True, header_style="bold")
        storage_table.add_column("Metric")
        storage_table.add_column("Value")
        storage_table.add_row("Active bytes", _format_size(storage.total_size_bytes))
        if storage.extra.get("database"):
            storage_table.add_row("Database", str(storage.extra["database"]))
        if storage.extra.get("visible_rows") is not None:
            storage_table.add_row("Visible table rows", str(storage.extra["visible_rows"]))
        console.print(storage_table)
        console.print()

    databases = getattr(status, "databases", None) or []
    if databases:
        console.print("[bold green]Databases[/bold green]")
        db_table = Table(show_header=True, header_style="bold")
        db_table.add_column("Name")
        db_table.add_column("Owner")
        if verbose >= 1:
            db_table.add_column("Current")
            db_table.add_column("Default")

        for db in databases:
            row: List[str] = [db.name, db.owner or ""]
            if verbose >= 1:
                row.extend(
                    [
                        "Yes" if db.extra.get("is_current") else "No",
                        "Yes" if db.extra.get("is_default") else "No",
                    ]
                )
            db_table.add_row(*row)

        console.print(db_table)
        console.print()
