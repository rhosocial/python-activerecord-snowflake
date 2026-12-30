# src/rhosocial/activerecord/backend/impl/snowflake/introspection/status_introspector.py
"""Snowflake server status introspection.

Snowflake has no server-wide status endpoint: the answers a status report
wants are spread over three surfaces -- ``SHOW PARAMETERS`` for configuration,
``SHOW WAREHOUSES`` for compute, and the context functions plus
``INFORMATION_SCHEMA`` for the session and its storage -- so this module asks
each surface the question it actually answers, rather than inventing a single
statement that would only half-answer.

Sync and async are separate classes, as everywhere in this package:
``SnowflakeStatusIntrospector`` for the synchronous backend and
``AsyncSnowflakeStatusIntrospector`` for the thread-pool one. The SQL creators
and row parsers are shared through ``SnowflakeStatusIntrospectorMixin``.

**No statement here was executed against a Snowflake account.** This
repository has none. Each statement is reviewed against the vendor
documentation cited beside each statement, and the row shapes are pinned by tests
created from fabricated rows; neither the statements nor an account's answers are
verified against the service.
"""

from collections.abc import Mapping
from datetime import date, datetime
from decimal import Decimal
from typing import Any, List, Optional

from rhosocial.activerecord.backend.expression import (
    Column,
    CountFunction,
    FunctionCall,
    QueryStatement,
    RowCountWildcard,
    SumFunction,
)
from rhosocial.activerecord.backend.introspection.status import (
    AbstractStatusIntrospector,
    AsyncAbstractStatusIntrospector,
    ConnectionInfo,
    DatabaseBriefInfo,
    ServerOverview,
    SessionInfo,
    StatusCategory,
    StatusItem,
    StorageInfo,
    UserInfo,
)

from ..expression.introspection.introspection import (
    SnowflakeWarehouseListQueryStatement,
)
from ..expression.introspection.show import (
    SnowflakeShowObjectType,
    SnowflakeShowScope,
    SnowflakeShowStatement,
)

# --------------------------------------------------------------------------- #
# Tolerant row access
#
# The connector returns dicts, but a status introspector is also fed
# namedtuples and other row shapes by tests and by callers that hand it rows.
# SHOW columns are documented lower case while the result of a SELECT is upper
# case, so every read is case-insensitive rather than assuming one spelling.
# --------------------------------------------------------------------------- #


def _row_get(row: Any, *names: str, default: Any = None) -> Any:
    """Read one field from a dict-like or namedtuple-like row.

    Args:
        row: The row to read.
        *names: Candidate field names, most specific first.
        default: Returned when no candidate is present.

    Returns:
        The first matching value, or *default*.
    """
    mapping = None
    if isinstance(row, dict):
        mapping = row
    else:
        try:
            as_dict = row._asdict
        except AttributeError:
            as_dict = None
        if as_dict is not None:
            try:
                mapping = as_dict()
            except Exception:  # pragma: no cover - a malformed row is not fatal
                mapping = None
        elif isinstance(row, Mapping):
            try:
                mapping = {key: row[key] for key in row.keys()}
            except Exception:  # pragma: no cover - a malformed row is not fatal
                mapping = None
        elif not isinstance(row, type):
            try:
                mapping = vars(row)
            except TypeError:
                mapping = None

    if mapping is None:
        return default

    lowered = {str(key).lower(): value for key, value in mapping.items()}
    for name in names:
        if name.lower() in lowered:
            return lowered[name.lower()]
    return default


def _as_int(value: Any) -> Optional[int]:
    """Read a whole number, or ``None`` when the value is absent or not one."""
    if value is None:
        return None
    if isinstance(value, bool):
        return int(value)
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _as_flag(value: Any, default: bool = False) -> bool:
    """Read Snowflake's several booleans.

    ``SHOW`` spells them ``Y``/``N``, Information Schema ``YES``/``NO``, and
    some columns are real booleans. Accepting all three keeps one parser for
    every surface.
    """
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        return value.strip().lower() in ("y", "yes", "true", "1", "on")
    return default


def _json_value(value: Any) -> Any:
    """Coerce a row value to something ``json.dumps`` can carry.

    Status objects are serialized straight to JSON by the CLI, so a datetime
    or a Decimal smuggled into ``extra`` would fail at the last step rather
    than at the read.
    """
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        if value == value.to_integral_value():
            return int(value)
        return float(value)
    return str(value)


def _version_string(version: Any) -> str:
    """Format the backend's version tuple the way the CLI prints it."""
    if version is None:
        return ""
    if isinstance(version, (tuple, list)):
        return ".".join(str(part) for part in version)
    return str(version)


class SnowflakeStatusIntrospectorMixin:
    """Shared SQL creators and row parsers for the sync and async introspectors.

    Statements are expression trees, not strings: each creator hands the
    existing SHOW / Information Schema / query nodes to the dialect, which is
    the only place that knows Snowflake's grammar. The strings below are read
    only by tests and by the formatter they delegate to.
    """

    def _get_vendor_name(self) -> str:
        """Answer the vendor name the shared status types report."""
        return "Snowflake"

    # ------------------------------------------------------------------ #
    # SQL creators
    #
    # Each is reviewed against the vendor page named in its docstring. None
    # has been run against an account; see the module docstring.
    # ------------------------------------------------------------------ #

    def _parameters_sql(self) -> tuple:
        """``SHOW PARAMETERS IN ACCOUNT``: configuration as Snowflake reports it.

        Documentation: https://docs.snowflake.com/en/sql-reference/sql/show-parameters

        The account scope is the one the CLI's ``config`` family reads: session
        and object parameters vary per connection or per object, which is not
        the "server configuration" a status report is about. Reviewed against
        the vendor documentation; not executed against a real account.
        """
        return SnowflakeShowStatement(
            self.dialect,
            SnowflakeShowObjectType.PARAMETERS,
            in_scope=SnowflakeShowScope.ACCOUNT,
        ).to_sql()

    def _warehouses_sql(self) -> tuple:
        """``SHOW WAREHOUSES``: the account's compute, reused from introspection.

        Documentation: https://docs.snowflake.com/en/sql-reference/sql/show-warehouses

        The existing statement is reused rather than rebuilt so status and
        ``introspect warehouses`` cannot disagree about what a warehouse is.
        Reviewed against the vendor documentation; not executed against a real
        account.
        """
        return SnowflakeWarehouseListQueryStatement(self.dialect).to_sql()

    def _databases_sql(self) -> tuple:
        """``SHOW DATABASES``: the databases visible to the session's role.

        Documentation: https://docs.snowflake.com/en/sql-reference/sql/show-databases

        ``SHOW`` is chosen over ``INFORMATION_SCHEMA.DATABASES`` because the
        status surface asks for the database *brief* and this command is the
        documented account-level listing. Reviewed against the vendor
        documentation; not executed against a real account.
        """
        return SnowflakeShowStatement(self.dialect, SnowflakeShowObjectType.DATABASES).to_sql()

    def _users_sql(self) -> tuple:
        """``SHOW USERS``: the users the session's role can see.

        Documentation: https://docs.snowflake.com/en/sql-reference/sql/show-users

        Reviewed against the vendor documentation; not executed against a real
        account.
        """
        return SnowflakeShowStatement(self.dialect, SnowflakeShowObjectType.USERS).to_sql()

    def _session_sql(self) -> tuple:
        """One row of the context functions that describe this session.

        Snowflake exposes the current user, role, database, schema, warehouse
        and version as scalar context functions. There is no table to read, so
        the statement has no ``FROM``; the aliases are chosen so the row can
        be read without knowing which function produced each column.

        Reviewed against the vendor documentation; not executed against a real
        account.
        """
        return QueryStatement(
            self.dialect,
            select=[
                FunctionCall(self.dialect, "CURRENT_USER", alias="SESSION_USER"),
                FunctionCall(self.dialect, "CURRENT_ROLE", alias="SESSION_ROLE"),
                FunctionCall(self.dialect, "CURRENT_DATABASE", alias="SESSION_DATABASE"),
                FunctionCall(self.dialect, "CURRENT_SCHEMA", alias="SESSION_SCHEMA"),
                FunctionCall(self.dialect, "CURRENT_WAREHOUSE", alias="SESSION_WAREHOUSE"),
                FunctionCall(self.dialect, "CURRENT_VERSION", alias="SESSION_VERSION"),
            ],
        ).to_sql()

    def _storage_sql(self) -> tuple:
        """Sum the active bytes of the current database's billed tables.

        Documentation:
        https://docs.snowflake.com/en/sql-reference/info-schema/table_storage_metrics

        The view is database-level: it belongs to the session's current
        database, which is why the statement is qualified as
        ``INFORMATION_SCHEMA.TABLE_STORAGE_METRICS`` and takes no database
        argument. ``ACTIVE_BYTES`` is the column the vendor page documents as
        the currently active storage; ``SUM`` reduces it across the rows the
        role can see. ``COUNT(*)`` is selected too, so an empty and a
        zero-valued answer can be told apart in ``extra``.

        Reviewed against the vendor documentation; not executed against a real
        account.
        """
        active_bytes = Column(
            self.dialect,
            "ACTIVE_BYTES",
            table="m",
            table_need_quote=False,
            name_need_quote=False,
        )
        source = self.dialect._information_schema_view("TABLE_STORAGE_METRICS", alias="m")
        return QueryStatement(
            self.dialect,
            select=[
                SumFunction(self.dialect, active_bytes).as_("ACTIVE_BYTES"),
                CountFunction(self.dialect, RowCountWildcard(self.dialect)).as_("VISIBLE_ROWS"),
            ],
            from_=source,
        ).to_sql()

    # ------------------------------------------------------------------ #
    # Row parsers (pure: no I/O, shared by both directions)
    # ------------------------------------------------------------------ #

    def _parse_parameters(self, rows: List[Any]) -> List[StatusItem]:
        """Map ``SHOW PARAMETERS`` rows to configuration status items.

        The documented columns are ``key``, ``value``, ``default``, ``level``,
        ``description`` and ``type``. ``level`` and ``type`` are kept in
        ``extra``: they say where the value came from and what kind of value
        it is, which a flat ``name``/``value`` pair cannot.
        """
        items = []
        for row in rows:
            name = _row_get(row, "KEY", "NAME")
            if not name:
                continue
            items.append(
                StatusItem(
                    name=str(name),
                    value=_json_value(_row_get(row, "VALUE")),
                    category=StatusCategory.CONFIGURATION,
                    description=_row_get(row, "DESCRIPTION"),
                    default_value=_json_value(_row_get(row, "DEFAULT")),
                    extra={
                        "level": _json_value(_row_get(row, "LEVEL")),
                        "type": _json_value(_row_get(row, "TYPE")),
                    },
                )
            )
        return items

    def _parse_warehouses(self, rows: List[Any]) -> List[StatusItem]:
        """Map ``SHOW WAREHOUSES`` rows to performance status items.

        One warehouse is one metric: its state is the value, and the size,
        cluster range, queue depth and auto-suspend setting are the extra
        fields a reader needs to interpret that state. The columns are the
        documented lower-case ``SHOW`` spelling; ``_row_get`` bridges the case.
        """
        items = []
        for row in rows:
            name = _row_get(row, "NAME")
            if not name:
                continue
            items.append(
                StatusItem(
                    name=str(name),
                    value=_row_get(row, "STATE"),
                    category=StatusCategory.PERFORMANCE,
                    description=f"Warehouse {name}",
                    extra={
                        "size": _json_value(_row_get(row, "SIZE")),
                        "type": _json_value(_row_get(row, "TYPE")),
                        "min_cluster_count": _as_int(_row_get(row, "MIN_CLUSTER_COUNT")),
                        "max_cluster_count": _as_int(_row_get(row, "MAX_CLUSTER_COUNT")),
                        "started_clusters": _as_int(_row_get(row, "STARTED_CLUSTERS")),
                        "running": _as_int(_row_get(row, "RUNNING")),
                        "queued": _as_int(_row_get(row, "QUEUED")),
                        "auto_suspend": _as_int(_row_get(row, "AUTO_SUSPEND")),
                        "auto_resume": _as_flag(_row_get(row, "AUTO_RESUME")),
                        "is_current": _as_flag(_row_get(row, "IS_CURRENT")),
                        "is_default": _as_flag(_row_get(row, "IS_DEFAULT")),
                    },
                )
            )
        return items

    def _parse_databases(self, rows: List[Any]) -> List[DatabaseBriefInfo]:
        """Map ``SHOW DATABASES`` rows to the shared brief database record.

        Columns read: ``name``, ``owner``, ``is_default``, ``is_current``,
        ``is_transient``, ``retention_time``, ``comment`` and ``options``.
        ``created_on`` is carried as an ISO string in ``extra`` because the
        shared record has no timestamp slot.
        """
        databases = []
        for row in rows:
            name = _row_get(row, "NAME")
            if not name:
                continue
            databases.append(
                DatabaseBriefInfo(
                    name=str(name),
                    owner=_row_get(row, "OWNER"),
                    extra={
                        "is_default": _as_flag(_row_get(row, "IS_DEFAULT")),
                        "is_current": _as_flag(_row_get(row, "IS_CURRENT")),
                        "is_transient": _as_flag(_row_get(row, "IS_TRANSIENT")),
                        "retention_time": _as_int(_row_get(row, "RETENTION_TIME")),
                        "created_on": _json_value(_row_get(row, "CREATED_ON")),
                        "comment": _json_value(_row_get(row, "COMMENT")),
                        "options": _json_value(_row_get(row, "OPTIONS")),
                    },
                )
            )
        return databases

    def _parse_users(self, rows: List[Any]) -> List[UserInfo]:
        """Map ``SHOW USERS`` rows to the shared user record.

        ``SHOW USERS`` names users, not roles; the role assignment a user
        inherits is its ``default_role``, so it is kept in ``extra`` rather
        than in ``roles``, which the shared type describes as assigned roles.
        ``is_superuser`` stays false: Snowflake's superuser is a role
        (``ACCOUNTADMIN``), not a property of a user, and no column here
        reports it.
        """
        users = []
        for row in rows:
            name = _row_get(row, "NAME")
            if not name:
                continue
            users.append(
                UserInfo(
                    name=str(name),
                    extra={
                        "login_name": _json_value(_row_get(row, "LOGIN_NAME")),
                        "display_name": _json_value(_row_get(row, "DISPLAY_NAME")),
                        "disabled": _as_flag(_row_get(row, "DISABLED")),
                        "default_role": _json_value(_row_get(row, "DEFAULT_ROLE")),
                        "default_warehouse": _json_value(_row_get(row, "DEFAULT_WAREHOUSE")),
                        "default_namespace": _json_value(_row_get(row, "DEFAULT_NAMESPACE")),
                        "has_password": _as_flag(_row_get(row, "HAS_PASSWORD")),
                        "has_rsa_public_key": _as_flag(_row_get(row, "HAS_RSA_PUBLIC_KEY")),
                        "owner": _json_value(_row_get(row, "OWNER")),
                        "comment": _json_value(_row_get(row, "COMMENT")),
                        "created_on": _json_value(_row_get(row, "CREATED_ON")),
                    },
                )
            )
        return users

    def _parse_session(self, row: Any) -> SessionInfo:
        """Map the context-function row to the shared session record.

        The role, warehouse and version have no slot on ``SessionInfo``, so
        they live in ``extra``; the user, database and schema are the three
        the shared type names.
        """
        return SessionInfo(
            user=_row_get(row, "SESSION_USER", "CURRENT_USER"),
            database=_row_get(row, "SESSION_DATABASE", "CURRENT_DATABASE"),
            schema=_row_get(row, "SESSION_SCHEMA", "CURRENT_SCHEMA"),
            extra={
                "role": _row_get(row, "SESSION_ROLE", "CURRENT_ROLE"),
                "warehouse": _row_get(row, "SESSION_WAREHOUSE", "CURRENT_WAREHOUSE"),
                "version": _row_get(row, "SESSION_VERSION", "CURRENT_VERSION"),
            },
        )

    def _parse_storage(self, rows: List[Any], database: str) -> StorageInfo:
        """Map the aggregate row to ``StorageInfo``, keeping absence visible.

        A ``NULL`` sum is not ``0``: the view is documented to return no rows
        for roles other than ``ACCOUNTADMIN``, so an unreadable total is
        reported as ``None`` with the reason in ``extra`` rather than as a
        measured zero.
        """
        row = rows[0] if rows else None
        visible_rows = _as_int(_row_get(row, "VISIBLE_ROWS"))
        active_bytes = _as_int(_row_get(row, "ACTIVE_BYTES"))

        storage = StorageInfo(
            total_size_bytes=active_bytes,
            extra={
                "database": database,
                "metric": "ACTIVE_BYTES",
                "source": "INFORMATION_SCHEMA.TABLE_STORAGE_METRICS",
                "visible_rows": visible_rows,
            },
        )
        if active_bytes is None:
            if visible_rows == 0:
                storage.extra["reason"] = (
                    "the view returned no rows; TABLE_STORAGE_METRICS is documented "
                    "to return no rows for roles other than ACCOUNTADMIN"
                )
            else:
                storage.extra["reason"] = (
                    "SUM(ACTIVE_BYTES) returned NULL for the rows this role can see"
                )
        return storage

    def _create_overview(
        self,
        version: str,
        session: SessionInfo,
        configuration: List[StatusItem],
        performance: List[StatusItem],
        connections: ConnectionInfo,
        storage: StorageInfo,
        databases: List[DatabaseBriefInfo],
        users: List[UserInfo],
    ) -> ServerOverview:
        """Assemble the shared overview from the answers collected above."""
        config = self._backend.config
        try:
            account = config.account
        except AttributeError:
            account = None
        return ServerOverview(
            server_version=version,
            server_vendor=self._get_vendor_name(),
            server_name=account,
            session=session,
            configuration=configuration,
            performance=performance,
            connections=connections,
            storage=storage,
            databases=databases,
            users=users,
            extra={"account": account},
        )


class SnowflakeStatusIntrospector(SnowflakeStatusIntrospectorMixin, AbstractStatusIntrospector):
    """Synchronous Snowflake status introspector.

    Usage::

        backend = SnowflakeBackend(connection_config=config)
        backend.connect()
        status = backend.introspector.status.get_overview()
        print(status.server_version)
    """

    def __init__(self, backend: Any, executor: Any) -> None:
        super().__init__(backend)
        self._executor = executor

    def get_overview(self) -> ServerOverview:
        """Get the complete Snowflake status overview.

        Each family is read by its own statement; nothing is inferred from
        another family's answer. The version comes from the backend, which
        caches it after the first read.
        """
        session = self.get_session_info()
        return self._create_overview(
            version=_version_string(self._backend.get_server_version()),
            session=session,
            configuration=self.list_configuration(),
            performance=self.list_performance_metrics(),
            connections=self.get_connection_info(),
            storage=self._storage_info_for_session(session),
            databases=self.list_databases(),
            users=self.list_users(),
        )

    def list_configuration(self, category: Optional[StatusCategory] = None) -> List[StatusItem]:
        """List account parameters from ``SHOW PARAMETERS IN ACCOUNT``.

        Args:
            category: Optional category filter; only ``CONFIGURATION`` can
                match, because that is the category this family reports.
        """
        if category is not None and category != StatusCategory.CONFIGURATION:
            return []
        sql, params = self._parameters_sql()
        return self._parse_parameters(self._executor.execute(sql, params))

    def list_performance_metrics(
        self, category: Optional[StatusCategory] = None
    ) -> List[StatusItem]:
        """List one item per warehouse from ``SHOW WAREHOUSES``.

        Args:
            category: Optional category filter; only ``PERFORMANCE`` can match.
        """
        if category is not None and category != StatusCategory.PERFORMANCE:
            return []
        sql, params = self._warehouses_sql()
        return self._parse_warehouses(self._executor.execute(sql, params))

    def get_connection_info(self) -> ConnectionInfo:
        """Connection information Snowflake is able to publish.

        Snowflake does not expose a session-concurrency limit through the
        statements a normal role can read, so the counts stay ``None`` and
        ``extra`` says why. Reporting a guessed maximum would be worse than
        reporting none.
        """
        return ConnectionInfo(
            extra={
                "note": (
                    "Snowflake does not publish a session-concurrency limit; "
                    "active/idle counts would require a session-history read "
                    "that this status statement does not perform"
                )
            }
        )

    def get_storage_info(self) -> StorageInfo:
        """Active bytes summed over the current database's visible tables."""
        return self._storage_info_for_session(self.get_session_info())

    def _storage_info_for_session(self, session: SessionInfo) -> StorageInfo:
        """Read storage for the session's current database, or say why not.

        ``TABLE_STORAGE_METRICS`` is database-level, so a session with no
        current database has no view to read. That is reported as an empty
        ``StorageInfo`` with the reason in ``extra``, not as a zero.
        """
        database = session.database
        if not database:
            return StorageInfo(
                extra={
                    "reason": (
                        "the session has no current database; "
                        "TABLE_STORAGE_METRICS is a database-level view"
                    )
                }
            )
        sql, params = self._storage_sql()
        try:
            rows = self._executor.execute(sql, params)
        except Exception as error:
            return StorageInfo(
                extra={
                    "database": database,
                    "reason": "TABLE_STORAGE_METRICS could not be read",
                    "detail": str(error),
                }
            )
        return self._parse_storage(rows, database)

    def list_databases(self) -> List[DatabaseBriefInfo]:
        """List databases visible to the session's role, from ``SHOW DATABASES``."""
        sql, params = self._databases_sql()
        return self._parse_databases(self._executor.execute(sql, params))

    def list_users(self) -> List[UserInfo]:
        """List users visible to the session's role, from ``SHOW USERS``."""
        sql, params = self._users_sql()
        return self._parse_users(self._executor.execute(sql, params))

    def get_session_info(self) -> SessionInfo:
        """The current user, role, database, schema, warehouse and version."""
        sql, params = self._session_sql()
        rows = self._executor.execute(sql, params)
        return self._parse_session(rows[0] if rows else None)


class AsyncSnowflakeStatusIntrospector(
    SnowflakeStatusIntrospectorMixin, AsyncAbstractStatusIntrospector
):
    """Asynchronous Snowflake status introspector.

    The asynchronous twin of :class:`SnowflakeStatusIntrospector`: the SQL
    creators and parsers are shared, and only the execution is awaited.

    Usage::

        backend = AsyncSnowflakeBackend(connection_config=config)
        await backend.connect()
        status = await backend.introspector.status.get_overview()
    """

    def __init__(self, backend: Any, executor: Any) -> None:
        super().__init__(backend)
        self._executor = executor

    async def get_overview(self) -> ServerOverview:
        """Get the complete Snowflake status overview, awaited."""
        session = await self.get_session_info()
        return self._create_overview(
            version=_version_string(await self._backend.get_server_version()),
            session=session,
            configuration=await self.list_configuration(),
            performance=await self.list_performance_metrics(),
            connections=await self.get_connection_info(),
            storage=await self._storage_info_for_session(session),
            databases=await self.list_databases(),
            users=await self.list_users(),
        )

    async def list_configuration(
        self, category: Optional[StatusCategory] = None
    ) -> List[StatusItem]:
        """List account parameters from ``SHOW PARAMETERS IN ACCOUNT``."""
        if category is not None and category != StatusCategory.CONFIGURATION:
            return []
        sql, params = self._parameters_sql()
        return self._parse_parameters(await self._executor.execute(sql, params))

    async def list_performance_metrics(
        self, category: Optional[StatusCategory] = None
    ) -> List[StatusItem]:
        """List one item per warehouse from ``SHOW WAREHOUSES``."""
        if category is not None and category != StatusCategory.PERFORMANCE:
            return []
        sql, params = self._warehouses_sql()
        return self._parse_warehouses(await self._executor.execute(sql, params))

    async def get_connection_info(self) -> ConnectionInfo:
        """The same answer as the synchronous twin: no published limit."""
        return ConnectionInfo(
            extra={
                "note": (
                    "Snowflake does not publish a session-concurrency limit; "
                    "active/idle counts would require a session-history read "
                    "that this status statement does not perform"
                )
            }
        )

    async def get_storage_info(self) -> StorageInfo:
        """Active bytes summed over the current database's visible tables."""
        return await self._storage_info_for_session(await self.get_session_info())

    async def _storage_info_for_session(self, session: SessionInfo) -> StorageInfo:
        """Await the synchronous twin's storage answer."""
        database = session.database
        if not database:
            return StorageInfo(
                extra={
                    "reason": (
                        "the session has no current database; "
                        "TABLE_STORAGE_METRICS is a database-level view"
                    )
                }
            )
        sql, params = self._storage_sql()
        try:
            rows = await self._executor.execute(sql, params)
        except Exception as error:
            return StorageInfo(
                extra={
                    "database": database,
                    "reason": "TABLE_STORAGE_METRICS could not be read",
                    "detail": str(error),
                }
            )
        return self._parse_storage(rows, database)

    async def list_databases(self) -> List[DatabaseBriefInfo]:
        """List databases visible to the session's role."""
        sql, params = self._databases_sql()
        return self._parse_databases(await self._executor.execute(sql, params))

    async def list_users(self) -> List[UserInfo]:
        """List users visible to the session's role."""
        sql, params = self._users_sql()
        return self._parse_users(await self._executor.execute(sql, params))

    async def get_session_info(self) -> SessionInfo:
        """The current user, role, database, schema, warehouse and version."""
        sql, params = self._session_sql()
        rows = await self._executor.execute(sql, params)
        return self._parse_session(rows[0] if rows else None)
