# src/rhosocial/activerecord/backend/impl/snowflake/cli/connection.py
"""Connection argument parsing and backend creation for Snowflake CLI."""

import os


def add_connection_args(parser):
    """Add Snowflake connection arguments to a subcommand parser."""
    parser.add_argument(
        "--account",
        default=os.getenv("SNOWFLAKE_ACCOUNT"),
        help="Snowflake account identifier (env: SNOWFLAKE_ACCOUNT)",
    )
    parser.add_argument(
        "--host",
        default=os.getenv("SNOWFLAKE_HOST"),
        help="Snowflake host (env: SNOWFLAKE_HOST)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.getenv("SNOWFLAKE_PORT", "443")),
        help="Snowflake port (env: SNOWFLAKE_PORT, default: 443)",
    )
    parser.add_argument(
        "--database",
        default=os.getenv("SNOWFLAKE_DATABASE"),
        help="Snowflake database (env: SNOWFLAKE_DATABASE)",
    )
    parser.add_argument(
        "--schema",
        default=os.getenv("SNOWFLAKE_SCHEMA", "PUBLIC"),
        help="Snowflake schema (env: SNOWFLAKE_SCHEMA, default: PUBLIC)",
    )
    parser.add_argument(
        "--warehouse",
        default=os.getenv("SNOWFLAKE_WAREHOUSE"),
        help="Snowflake warehouse (env: SNOWFLAKE_WAREHOUSE)",
    )
    parser.add_argument(
        "--role",
        default=os.getenv("SNOWFLAKE_ROLE"),
        help="Snowflake role (env: SNOWFLAKE_ROLE)",
    )
    parser.add_argument(
        "--user",
        default=os.getenv("SNOWFLAKE_USER"),
        help="Snowflake user (env: SNOWFLAKE_USER)",
    )
    parser.add_argument(
        "--password",
        default=os.getenv("SNOWFLAKE_PASSWORD"),
        help="Snowflake password (env: SNOWFLAKE_PASSWORD)",
    )
    parser.add_argument(
        "--authenticator",
        default=os.getenv("SNOWFLAKE_AUTHENTICATOR"),
        help="Authentication method (env: SNOWFLAKE_AUTHENTICATOR)",
    )
    parser.add_argument(
        "--async",
        "--use-async",
        action="store_true",
        dest="is_async",
        help="Use asynchronous backend (--use-async is accepted as an alias).",
    )
    parser.add_argument(
        "--named-connection",
        dest="named_connection",
        metavar="QUALIFIED_NAME",
        help="Named connection from Python module (e.g., myapp.connections.prod_db).",
    )
    parser.add_argument(
        "--conn-param",
        action="append",
        metavar="KEY=VALUE",
        default=[],
        dest="connection_params",
        help=(
            "Connection parameter override for a named connection. "
            "Can be specified multiple times."
        ),
    )


def add_version_arg(parser):
    """Add --version argument (used only by info subcommand)."""
    parser.add_argument(
        "--version",
        type=str,
        default=None,
        help='Snowflake version to simulate (e.g., "8.0.0"). Default: 8.0.0.',
    )


def create_connection_parent_parser():
    """Create a parent parser with connection and output arguments.

    Used by the shared CLI helpers (named-expression, named-procedure,
    named-procedure-graph, named-migration) that require a parent parser
    carrying connection parameters.
    """
    import argparse

    parent = argparse.ArgumentParser(add_help=False)
    add_connection_args(parent)

    from .output import OUTPUT_CHOICES

    parent.add_argument(
        "-o",
        "--output",
        choices=OUTPUT_CHOICES,
        default="table",
        help='Output format. Defaults to "table" if rich is installed.',
    )
    parent.add_argument(
        "--rich-ascii",
        action="store_true",
        help="Use ASCII characters for rich table borders.",
    )
    return parent


def resolve_connection_config_from_args(args):
    """Resolve Snowflake connection config from parsed args.

    Priority order:
        1. --named-connection + --conn-param
        2. Explicit connection parameters (--account, --host, etc.)
        3. Default values
    """
    from rhosocial.activerecord.backend.named_connection import NamedConnectionResolver
    from rhosocial.activerecord.backend.named_connection.cli import parse_params

    from rhosocial.activerecord.backend.impl.snowflake.config import SnowflakeConnectionConfig

    named_conn = getattr(args, "named_connection", None)
    conn_params = getattr(args, "connection_params", [])

    if conn_params:
        conn_params = parse_params(conn_params)
    else:
        conn_params = {}

    if named_conn:
        resolver = NamedConnectionResolver(named_conn).load()
        return resolver.resolve(conn_params)

    return SnowflakeConnectionConfig(
        host=getattr(args, "host", None),
        port=getattr(args, "port", None) or 443,
        database=getattr(args, "database", None),
        username=getattr(args, "user", None),
        password=getattr(args, "password", None) or "",
        account=getattr(args, "account", None),
        warehouse=getattr(args, "warehouse", None),
        schema=getattr(args, "schema", None),
        role=getattr(args, "role", None),
        authenticator=getattr(args, "authenticator", None),
    )
