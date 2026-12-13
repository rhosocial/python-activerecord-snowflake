# src/rhosocial/activerecord/backend/impl/snowflake/cli/info.py
"""info subcommand -- Snowflake's adapter over the shared info command.

The shared command (``rhosocial.activerecord.backend.cli.info``) owns the
section vocabulary, the rendering, the JSON envelope and the exit codes. This
module supplies only what is Snowflake's own: the connection flags, the backend
factory, the capability protocol families, the vendor protocols and the
``--version`` flag.
"""

from rhosocial.activerecord.backend.cli import info as info_cli
from rhosocial.activerecord.backend.dialect.protocols import (
    AdvancedGroupingSupport,
    ArraySupport,
    ConstraintSupport,
    CTESupport,
    DataProfileIntrospectionSupport,
    DdlExtractionIntrospectionSupport,
    ExplainSupport,
    FilterClauseSupport,
    IndexObjectSupport,
    JoinSupport,
    JSONSupport,
    LateralJoinSupport,
    MergeSupport,
    NamespaceSupport,
    OperationalStatsIntrospectionSupport,
    QualifyClauseSupport,
    ReturningSupport,
    StructureIntrospectionSupport,
    TransactionControlSupport,
    UpsertSupport,
    ViewObjectSupport,
    WindowFunctionSupport,
)
from rhosocial.activerecord.backend.impl.snowflake.protocols import (
    SnowflakeArraySupport,
    SnowflakeCloneSupport,
    SnowflakeStageSupport,
    SnowflakeTimeTravelSupport,
    SnowflakeVariantSupport,
)
from rhosocial.activerecord.logging.defaults import get_logger

from .connection import (
    add_connection_args,
    add_version_arg,
    resolve_connection_config_from_args,
)

logger = get_logger("rhosocial.activerecord.backend.snowflake")

#: Core capability families Snowflake reports, in display order. The
#: Snowflake-only protocols are not here: they are the vendor family, which the
#: shared command appends as ``Snowflake-specific``.
PROTOCOL_FAMILY_GROUPS = {
    "Query Features": [
        WindowFunctionSupport,
        CTESupport,
        FilterClauseSupport,
        AdvancedGroupingSupport,
    ],
    "JOIN Support": [JoinSupport, LateralJoinSupport],
    "Data Types": [JSONSupport, ArraySupport],
    "DML Features": [ReturningSupport, UpsertSupport, MergeSupport],
    "Transaction Control": [TransactionControlSupport],
    "Query Analysis": [ExplainSupport, QualifyClauseSupport],
    "Named objects - View & Namespace": [ViewObjectSupport, NamespaceSupport],
    "DDL - Index & Constraint": [IndexObjectSupport, ConstraintSupport],
    # Core's introspection surface is four families, one per question: what the
    # catalogue declares, how objects have behaved, what the rows look like,
    # and the text that recreates an object. Reporting them separately keeps a
    # family's answer visible instead of averaged into a single line.
    "Introspection": [
        StructureIntrospectionSupport,
        OperationalStatsIntrospectionSupport,
        DataProfileIntrospectionSupport,
        DdlExtractionIntrospectionSupport,
    ],
}

#: Snowflake's own capability protocols, reported as the vendor family.
VENDOR_PROTOCOLS = [
    SnowflakeTimeTravelSupport,
    SnowflakeVariantSupport,
    SnowflakeArraySupport,
    SnowflakeCloneSupport,
    SnowflakeStageSupport,
]


class SnowflakeInfoCliAdapter:
    """Snowflake's answers to the shared info command's adapter questions."""

    def add_connection_args(self, parser):
        add_connection_args(parser)

    def open_backend(self, args):
        from rhosocial.activerecord.backend.impl.snowflake.backend import (
            SnowflakeBackend,
        )

        backend = SnowflakeBackend(connection_config=resolve_connection_config_from_args(args))
        wants_connection = (
            getattr(args, "account", None)
            or getattr(args, "database", None)
            or getattr(args, "named_connection", None)
        )
        if wants_connection:
            try:
                backend.connect()
            except Exception as exc:  # noqa: BLE001 -- an offline report is legitimate
                logger.warning("Could not connect to Snowflake for introspection: %s", exc)
                logger.warning("Reporting the constructed dialect instead.")
        if getattr(backend, "_connection", None) is None:
            # No server was reached. SnowflakeBackend.get_server_version()
            # falls back to the configured feature version, which the shared
            # command would label "adapted from a live server"; an unconnected
            # backend has no live answer.
            backend.get_server_version = lambda: None
        return backend

    def protocol_families(self):
        return PROTOCOL_FAMILY_GROUPS

    def vendor_protocols(self):
        return VENDOR_PROTOCOLS

    def version_arg(self, parser):
        add_version_arg(parser)


ADAPTER = SnowflakeInfoCliAdapter()


def create_parser(subparsers):
    """Register the ``info`` subcommand."""
    return info_cli.register(subparsers, ADAPTER)


def handle(args):
    """Handle the ``info`` subcommand."""
    return info_cli.run(args, ADAPTER)


__all__ = ["ADAPTER", "PROTOCOL_FAMILY_GROUPS", "VENDOR_PROTOCOLS", "create_parser", "handle"]
