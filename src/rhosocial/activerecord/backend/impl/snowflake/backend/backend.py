# src/rhosocial/activerecord/backend/impl/snowflake/backend/backend.py
"""Snowflake synchronous backend implementation.

This module provides the concrete implementation for interacting with Snowflake databases,
handling connections, queries, transactions, and type adaptations tailored for Snowflake's
specific behaviors and SQL dialect.
"""
import logging
import threading
from typing import Tuple

from rhosocial.activerecord.backend.base import StorageBackend, ensure_reconnect_allowed
from rhosocial.activerecord.backend.config import VersionMixin
from rhosocial.activerecord.backend.errors import (
    ConnectionError,
)
from rhosocial.activerecord.backend.introspection.backend_mixin import IntrospectorBackendMixin
from ..config import SnowflakeConnectionConfig
from ..dialect import SnowflakeDialect
from ..explain import SnowflakeExplainBackendMixin
from ..mixins import SnowflakeBackendMixin, SnowflakeConcurrencyMixin
from ..transaction import SnowflakeTransactionManager

# Developer-authored capability probes. They are declared constants, not SQL
# assembled from caller input: no value is ever concatenated into them.
_PING_SQL = "SELECT 1"
_SERVER_VERSION_SQL = "SELECT CURRENT_VERSION()"


class SnowflakeBackend(
    SnowflakeExplainBackendMixin,
    IntrospectorBackendMixin,
    SnowflakeBackendMixin,
    SnowflakeConcurrencyMixin,
    StorageBackend,
):
    """Snowflake-specific backend implementation (synchronous).

    Uses snowflake-connector-python for database connectivity.

    EXPLAIN:
        ``explain()`` comes from :class:`SnowflakeExplainBackendMixin` and
        returns a :class:`SnowflakeExplainResult`. Snowflake's bare ``EXPLAIN``
        returns the TABULAR plan (the default); ``USING TEXT`` / ``USING JSON``
        return one ``content`` cell. The result implements no
        ``analyze_index_usage``: the engine has no secondary indexes to report
        on. See the result type for what the pruning fields do say.

    Execution notes:
        ``execute``/``execute_many`` come from the core execution pipeline and
        are not overridden. Snowflake has no row-level locking and no
        deadlock/lock-wait semantics, so execute failures never surface as
        ``LockError`` or ``DeadlockError``; they keep the driver's own
        operational/programming category. The backend defines no
        ``_handle_auto_commit``, so execute relies on the driver's
        ``autocommit`` setting (``True`` by default) rather than issuing an
        extra commit.
    """

    def __init__(self, **kwargs):
        """Initialize Snowflake backend with connection configuration.

        Args:
            version: Expected Snowflake server version tuple.
                    Defaults to (8, 0, 0). Can be passed as 'version' in kwargs.
        """
        connection_config = kwargs.get('connection_config')
        # The version may arrive either as an explicit kwarg or through the
        # connection config. Honour the config's value when the caller did not
        # override it — otherwise a scenario that pinned a version (e.g. an
        # emulator declaring an older server) would be silently reset to the
        # default and answer capabilities for a different server.
        version = kwargs.pop('version', None)
        if version is None and isinstance(connection_config, VersionMixin):
            version = connection_config.version
        version = version or (8, 0, 0)

        if connection_config is None:
            config_params = {}
            snowflake_params = [
                'host', 'port', 'database', 'username', 'password',
                'account', 'warehouse', 'schema', 'schema_name', 'role',
                'authenticator', 'private_key', 'private_key_path',
                'private_key_passphrase', 'token', 'oauth_token',
                'autocommit', 'client_session_keep_alive',
                'client_session_keep_alive_heartbeat_frequency',
                'session_parameters', 'network_timeout', 'login_timeout',
                'ssl_ca', 'ssl_cert', 'ssl_key',
                'charset', 'timezone', 'version',
                'log_queries', 'log_level',
                'pool_size', 'pool_timeout',
            ]
            for param in snowflake_params:
                if param in kwargs:
                    config_params[param] = kwargs[param]

            config_params.setdefault('autocommit', True)
            config_params['version'] = version
            kwargs['connection_config'] = SnowflakeConnectionConfig(**config_params)

        super().__init__(**kwargs)
        self._version = version
        # Serialises connect/disconnect/reconnect/ping. Re-entrant because
        # ping() holds it while _reconnect() re-enters through connect().
        self._connection_lock = threading.RLock()
        self._dialect_cache = None
        self._register_snowflake_adapters()

    @property
    def dialect(self) -> SnowflakeDialect:
        """Get the Snowflake dialect instance."""
        return self._dialect_instance

    @property
    def transaction_manager(self) -> SnowflakeTransactionManager:
        """Get the lazy-initialized Snowflake transaction manager.

        The core mixin declares this property abstract; without a concrete
        override ``bulk_create()`` and other paths that open a transaction
        fail with ``'NoneType' object has no attribute 'transaction'``.
        """
        if self._transaction_manager is None:
            if self._connection is None:
                self.connect()
            self._transaction_manager = SnowflakeTransactionManager(self, self.logger)
        return self._transaction_manager

    def connect(self) -> None:
        """Establish a connection to the Snowflake database."""
        with self._connection_lock:
            # Two threads that both saw "no connection" must not each open
            # one: the second would overwrite the first and leak it.
            if self._connection is not None:
                self._connected = True
                return
            try:
                import snowflake.connector
                config = self.config
                conn_params = {
                    'user': config.username,
                    'password': config.password,
                    'account': config.account,
                    'database': config.database,
                }
                if config.warehouse:
                    conn_params['warehouse'] = config.warehouse
                schema = config.schema or config.schema_name
                if schema:
                    conn_params['schema'] = schema
                if config.role:
                    conn_params['role'] = config.role
                if config.authenticator:
                    conn_params['authenticator'] = config.authenticator
                if config.session_parameters:
                    conn_params['session_parameters'] = config.session_parameters

                self._connection = snowflake.connector.connect(**conn_params)
                self._connected = True
                self.log(logging.INFO, "Connected to Snowflake")
            except Exception as e:
                raise ConnectionError(f"Failed to connect to Snowflake: {e}") from e

    def disconnect(self) -> None:
        """Close the connection to the Snowflake database.

        An active transaction is rolled back first. Whatever happens to that
        rollback (it typically fails when the session already died), the
        connection and the transaction manager are cleared in ``finally``:
        keeping a dead connection around would let the next statement silently
        run outside the caller's transaction.
        """
        with self._connection_lock:
            connection = self._connection
            manager = self._transaction_manager
            if connection is None:
                self._connection = None
                self._cursor = None
                self._transaction_manager = None
                self._connected = False
                self.log(logging.DEBUG, "Disconnect called on already closed connection")
                return

            self.log(logging.INFO, "Disconnecting from Snowflake")
            try:
                if manager is not None and manager.is_active:
                    self.log(logging.WARNING, "Active transaction detected during disconnect, rolling back")
                    try:
                        manager.rollback()
                    except Exception as exc:  # noqa: BLE001 - the close must still run
                        self.log(
                            logging.WARNING,
                            f"Rollback during disconnect failed; the transaction outcome is "
                            f"unknown and the manager is discarded: {exc}",
                        )
                connection.close()
            except Exception as e:
                self.log(logging.WARNING, f"Error disconnecting from Snowflake: {e}")
            finally:
                self._connection = None
                self._cursor = None
                self._transaction_manager = None
                self._connected = False

    def ping(self, reconnect: bool = True) -> bool:
        """Check if the connection is alive.

        Args:
            reconnect: Whether to attempt reconnection if the connection is dead.

        Returns:
            True if the connection is alive, False otherwise.

        Raises:
            ConnectionLostError: If a reconnect is needed while a transaction
                is active. The transaction owns the connection; replacing it
                would split the caller's work across two sessions.
        """
        with self._connection_lock:
            if self._connection is None:
                if not reconnect:
                    return False
                ensure_reconnect_allowed(self, "ping")
                try:
                    self.connect()
                    return True
                except ConnectionError as e:
                    self.log(logging.WARNING, f"Reconnection failed during ping: {e}")
                    return False
            try:
                cursor = self._connection.cursor()
                try:
                    cursor.execute(_PING_SQL)
                finally:
                    cursor.close()
                return True
            except Exception as e:
                self.log(logging.WARNING, f"Snowflake connection ping failed: {e}")
                if not reconnect:
                    return False
                # Raises ConnectionLostError instead of returning False when a
                # transaction owns the connection.
                if self._reconnect():
                    return True
                self.log(logging.WARNING, "Failed to reconnect")
                return False

    def _reconnect(self) -> bool:
        """Attempt to reconnect to Snowflake.

        Returns:
            True if reconnection was successful, False otherwise.

        Raises:
            ConnectionLostError: If a transaction owns the connection; the
                caller must roll it back or abort it first.
        """
        stale = self._connection
        with self._connection_lock:
            # Another thread may have replaced the connection while this one
            # waited for the lock; reconnecting again would kill a healthy one.
            if self._connection is not None and self._connection is not stale:
                return True
            ensure_reconnect_allowed(self, "reconnect")
            try:
                self.log(logging.INFO, "Attempting to reconnect...")
                self.disconnect()
                self.connect()
                self.log(logging.INFO, "Reconnection successful")
                return True
            except Exception as exc:
                self.log(logging.WARNING, f"Reconnection failed: {exc}")
                return False

    def _handle_error(self, error: Exception) -> None:
        """Handle and classify a Snowflake error.

        Framework ``DatabaseError`` instances are re-raised unchanged so
        callers can still catch ``ConnectionError``, ``TypeConversionError`` or
        ``TransactionError`` by their real type; they are never reclassified
        into a driver category. All other exceptions are translated into the
        shared error taxonomy and carry driver diagnostics (errno, SQLSTATE,
        operation, backend). Only transient infrastructure failures (network
        timeouts, service unavailability, lost connections) become retryable.

        Args:
            error: The exception to handle.

        Raises:
            The same instance when ``error`` is already a framework
            ``DatabaseError``; otherwise the appropriate rhosocial error based
            on classification.
        """
        self._raise_mapped_error(error)

    def get_server_version(self) -> Tuple[int, ...]:
        """Get the Snowflake server version.

        Returns:
            Version tuple (major, minor, patch).
        """
        if self._server_version_cache is not None:
            return self._server_version_cache

        if self._connection:
            try:
                cursor = self._connection.cursor()
                cursor.execute(_SERVER_VERSION_SQL)
                row = cursor.fetchone()
                cursor.close()
                if row:
                    version_str = row[0]
                    parts = version_str.split('.')
                    server_version = tuple(int(p) for p in parts if p.isdigit())
                    if server_version and server_version[0] > 0:
                        self._server_version_cache = server_version
                        return self._server_version_cache
            except Exception:
                pass

        return self._version

    def introspect_and_adapt(self) -> None:
        """Introspect the Snowflake database and adapt type mappings."""
        pass

    def _get_cursor(self):
        """Get a cursor from the current connection.

        Returns:
            A Snowflake cursor object.

        Raises:
            ConnectionError: If not connected to Snowflake.
        """
        if self._connection is None:
            raise ConnectionError("Not connected to Snowflake")
        return self._connection.cursor()

    def _create_query_result(self, cursor, data, duration):
        """Create the QueryResult, handling fakesnow/DuckDB RETURNING quirks.

        fakesnow (DuckDB-based emulator) has two issues with RETURNING:

        1. Column names are DuckDB metadata names instead of actual column
           names: "number of rows inserted", "number of rows updated",
           "number of rows deleted", "number of multi-joined rows updated".

        2. cursor.rowcount accumulates across operations on the same cursor,
           making it unreliable for DML affected_rows.

        When we detect these metadata column names we fix both issues:
        extract last_insert_id from INSERT data, and use the result-set
        length instead of cursor.rowcount for affected_rows.
        """
        from rhosocial.activerecord.backend.result import QueryResult

        try:
            last_insert_id = cursor.lastrowid
        except AttributeError:
            last_insert_id = None
        try:
            affected_rows = cursor.rowcount
        except AttributeError:
            affected_rows = 0

        # Detect fakesnow/DuckDB RETURNING quirks
        _FAKESNOW_COLUMNS = {
            "number of rows inserted",
            "number of rows updated",
            "number of rows deleted",
            "number of multi-joined rows updated",
        }

        if data and isinstance(data, list) and len(data) > 0:
            first_row = data[0]
            if isinstance(first_row, dict):
                row_keys = set(first_row.keys())
                if row_keys & _FAKESNOW_COLUMNS:
                    # fakesnow RETURNING detected
                    affected_rows = len(data)

                    # INSERT: extract PK value as last_insert_id
                    nri = first_row.get("number of rows inserted")
                    if nri is not None and isinstance(nri, int) and last_insert_id is None:
                        last_insert_id = nri

                    # Clear misleading data so core uses last_insert_id path
                    data = None

        return QueryResult(
            data=data,
            affected_rows=affected_rows,
            last_insert_id=last_insert_id,
            duration=duration,
        )

    def _process_result_set(self, cursor, is_select, column_adapters=None, column_mapping=None):
        """Process result set with Snowflake column name normalization.

        Snowflake stores unquoted identifiers as UPPERCASE, and
        ``cursor.description`` returns them as such.  Python model
        field names are lowercase by convention, so we normalise
        column names to lowercase before constructing row dicts so that
        ``_map_columns_to_fields()`` and ``remap_row_columns()`` can
        match them correctly.
        """
        if not is_select:
            return None
        try:
            rows = cursor.fetchall()
            if not rows:
                return []
            column_names = [desc[0].strip('"').lower() for desc in cursor.description]
            final_results = []
            adapters = column_adapters or {}
            mapping = column_mapping or {}
            for row in rows:
                row_dict = dict(zip(column_names, row))
                adapted_row = self.adapt_row_types(row_dict, adapters)
                final_row = self.remap_row_columns(adapted_row, mapping)
                final_results.append(final_row)
            return final_results
        except Exception as e:
            self.log(logging.DEBUG, f"Error processing result set: {str(e)}")
            raise

    def _create_introspector(self):
        """Create a SnowflakeIntrospector backed by a IntrospectorExecutor."""
        from rhosocial.activerecord.backend.introspection.executor import IntrospectorExecutor
        from ..introspection import SnowflakeIntrospector
        return SnowflakeIntrospector(self, IntrospectorExecutor(self))
