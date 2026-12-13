# src/rhosocial/activerecord/backend/impl/snowflake/cli/query.py
"""query subcommand - Execute SQL queries.

query requires connection arguments, output arguments, and --log-level.
snowflake-connector-python executes one statement per call, so multiple
statements in one invocation are refused rather than partially applied.
"""

import argparse
import asyncio
import logging
import sys

from rhosocial.activerecord.backend.errors import ConnectionError, QueryError
from rhosocial.activerecord.logging.defaults import get_logger

from rhosocial.activerecord.backend.impl.snowflake.backend import SnowflakeBackend
from rhosocial.activerecord.backend.impl.snowflake.backend.async_backend import (
    AsyncSnowflakeBackend,
)

from .connection import add_connection_args, resolve_connection_config_from_args
from .output import OUTPUT_CHOICES, RICH_AVAILABLE, create_provider

logger = get_logger("rhosocial.activerecord.backend.snowflake.cli.query")


def create_parser(subparsers):
    """Create the query subcommand parser."""
    parser = subparsers.add_parser(
        "query",
        help="Execute SQL query",
        epilog="""Examples:
  # Query a database
  %(prog)s --account myaccount --database mydb "SELECT * FROM users"

  # Query using a named connection
  %(prog)s --named-connection myapp.connections.prod_db "SELECT 1"

  # Execute SQL from a file
  %(prog)s --account myaccount --database mydb -f query.sql

  # Run asynchronously
  %(prog)s --account myaccount --database mydb --async "SELECT 1"

  # Using environment variables for connection
  export SNOWFLAKE_ACCOUNT=myaccount SNOWFLAKE_DATABASE=mydb SNOWFLAKE_USER=admin SNOWFLAKE_PASSWORD=secret
  %(prog)s "SELECT 1"

One statement per invocation: the connector executes a single statement per
call, so a second statement is refused.
""",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    # Output format
    parser.add_argument(
        "-o",
        "--output",
        choices=OUTPUT_CHOICES,
        default="table",
        help="Output format (default: table)",
    )

    # Connection arguments
    add_connection_args(parser)

    # Log level (query only)
    parser.add_argument(
        "--log-level",
        default="INFO",
        help="Set logging level (e.g., DEBUG, INFO)",
    )

    # Rich display options
    parser.add_argument(
        "--rich-ascii",
        action="store_true",
        help="Use ASCII characters for rich table borders.",
    )

    # query-specific arguments
    parser.add_argument(
        "sql",
        nargs="?",
        default=None,
        help="SQL query to execute. If not provided, reads from --file or stdin.",
    )
    parser.add_argument(
        "-f",
        "--file",
        default=None,
        help="Path to a file containing SQL to execute.",
    )

    return parser


def handle(args):
    """Handle the query subcommand."""
    # Set log level (query only)
    # The subcommand parser owns --log-level; getLevelName is the stdlib's
    # typed spelling->level lookup, so no level table is repeated here.
    numeric_level = logging.getLevelName(args.log_level.upper())
    if not isinstance(numeric_level, int):
        raise ValueError(f"Invalid log level: {args.log_level}")

    provider = create_provider(args.output, ascii_borders=args.rich_ascii)

    if RICH_AVAILABLE:
        from rhosocial.activerecord.backend.output_rich import RichOutputProvider

        if isinstance(provider, RichOutputProvider):
            from rich.console import Console
            from rich.logging import RichHandler

            handler = RichHandler(
                rich_tracebacks=True, show_path=False, console=Console(stderr=True)
            )
            logging.basicConfig(
                level=numeric_level, format="%(message)s", datefmt="[%X]", handlers=[handler]
            )
        else:
            logging.basicConfig(
                level=numeric_level,
                format="%(asctime)s - %(levelname)s - %(message)s",
                stream=sys.stderr,
            )
    else:
        logging.basicConfig(
            level=numeric_level,
            format="%(asctime)s - %(levelname)s - %(message)s",
            stream=sys.stderr,
        )

    provider.display_greeting()

    # Determine SQL source
    sql_source = None
    if args.sql:
        sql_source = args.sql
    elif args.file:
        try:
            with open(args.file, "r", encoding="utf-8") as f:
                sql_source = f.read()
        except FileNotFoundError:
            logger.error(f"Error: File not found at {args.file}")
            sys.exit(1)
    elif not sys.stdin.isatty():
        sql_source = sys.stdin.read()

    if not sql_source:
        msg = "Error: No SQL query provided. Use SQL argument, --file, or stdin."
        print(msg, file=sys.stderr)
        sys.exit(1)

    # The connector executes one statement per call; refuse a second one so a
    # partial batch is never silently applied.
    if ";" in sql_source.strip().rstrip(";"):
        logger.error("Error: Multiple SQL statements are not supported.")
        sys.exit(1)

    config = resolve_connection_config_from_args(args)
    kwargs = {"use_ascii": args.rich_ascii}

    if args.is_async:
        backend = AsyncSnowflakeBackend(connection_config=config)
        asyncio.run(_execute_query_async(sql_source, backend, provider, **kwargs))
    else:
        backend = SnowflakeBackend(connection_config=config)
        _execute_query_sync(sql_source, backend, provider, **kwargs)


# ---------------------------------------------------------------------------
# Internal helper functions
# ---------------------------------------------------------------------------


def _execute_query_sync(sql_query: str, backend: SnowflakeBackend, provider, **kwargs):
    """Execute a SQL query synchronously."""
    try:
        backend.connect()
        provider.display_query(sql_query, is_async=False)
        result = backend.execute(sql_query)

        if not result:
            provider.display_no_result_object()
        else:
            provider.display_success(result.affected_rows, result.duration)
            if result.data:
                provider.display_results(result.data, **kwargs)
            else:
                provider.display_no_data()

    except ConnectionError as e:
        provider.display_connection_error(e)
        sys.exit(1)
    except QueryError as e:
        provider.display_query_error(e)
        sys.exit(1)
    except Exception as e:
        provider.display_unexpected_error(e, is_async=False)
        sys.exit(1)
    finally:
        if backend._connection:  # type: ignore[attr-defined]
            backend.disconnect()
            provider.display_disconnect(is_async=False)


async def _execute_query_async(sql_query: str, backend: AsyncSnowflakeBackend, provider, **kwargs):
    """Execute a SQL query asynchronously."""
    try:
        await backend.connect()
        provider.display_query(sql_query, is_async=True)
        result = await backend.execute(sql_query)

        if not result:
            provider.display_no_result_object()
        else:
            provider.display_success(result.affected_rows, result.duration)
            if result.data:
                provider.display_results(result.data, **kwargs)
            else:
                provider.display_no_data()

    except ConnectionError as e:
        provider.display_connection_error(e)
        sys.exit(1)
    except QueryError as e:
        provider.display_query_error(e)
        sys.exit(1)
    except Exception as e:
        provider.display_unexpected_error(e, is_async=True)
        sys.exit(1)
    finally:
        if backend._connection:  # type: ignore[attr-defined]
            await backend.disconnect()
            provider.display_disconnect(is_async=True)
