# src/rhosocial/activerecord/backend/impl/snowflake/backend/async_backend.py
"""Snowflake asynchronous backend implementation.

EXPERIMENTAL — DO NOT USE IN PRODUCTION. snowflake-connector-python has no
native async API; this class exists only for API-shape parity and is not
recommended for production workloads. Use the synchronous ``SnowflakeBackend``
instead.

This module provides the async Snowflake backend using a thread pool
wrapper around the synchronous snowflake-connector-python driver,
since there is no native async driver for Snowflake.

IMPORTANT: This is a pseudo-async implementation. All I/O operations
are executed in a thread pool executor (``run_in_executor``), which
means:

1. Under high concurrency, the default ThreadPoolExecutor may become
   a bottleneck (default size: ``min(32, cpu_count + 4)``).
2. Performance benefits from uvloop or similar are lost — the
   underlying snowflake-connector-python calls remain synchronous.
3. To prevent connection storms, inject a bounded executor:

       from concurrent.futures import ThreadPoolExecutor
       backend = AsyncSnowflakeBackend(
           executor=ThreadPoolExecutor(max_workers=10),
           ...
       )

When a native async Snowflake connector becomes available, this
backend will be updated to use it transparently.
"""
import asyncio
import logging
from concurrent.futures import Executor
from typing import Optional, Tuple

from rhosocial.activerecord.backend.base import AsyncStorageBackend, ensure_reconnect_allowed
from rhosocial.activerecord.backend.errors import (
    ConnectionError,
)
from rhosocial.activerecord.backend.introspection.backend_mixin import IntrospectorBackendMixin
from ..config import SnowflakeConnectionConfig
from ..dialect import SnowflakeDialect
from ..explain import AsyncSnowflakeExplainBackendMixin
from ..mixins import SnowflakeBackendMixin, AsyncSnowflakeConcurrencyMixin
from ..async_transaction import AsyncSnowflakeTransactionManager


class AsyncSnowflakeBackend(
    AsyncSnowflakeExplainBackendMixin,
    IntrospectorBackendMixin,
    SnowflakeBackendMixin,
    AsyncSnowflakeConcurrencyMixin,
    AsyncStorageBackend,
):
    """Snowflake-specific async backend implementation.

    Uses asyncio thread pool to wrap the synchronous snowflake-connector-python
    driver for async compatibility. This follows the project's sync/async parity
    principle, providing the same API surface with async/await syntax.

    EXPLAIN:
        ``explain()`` comes from :class:`AsyncSnowflakeExplainBackendMixin` --
        the correlating asynchronous class, which awaits this backend's own
        ``fetch_all()`` rather than delegating to the synchronous backend. It
        returns the same :class:`SnowflakeExplainResult` the synchronous track
        returns.

    Execution notes:
        ``execute``/``execute_many`` come from the core execution pipeline and
        are not overridden. Snowflake has no row-level locking and no
        deadlock/lock-wait semantics, so execute failures never surface as
        ``LockError`` or ``DeadlockError``; they keep the driver's own
        operational/programming category. The backend defines no
        ``_handle_auto_commit``, so execute relies on the driver's
        ``autocommit`` setting (``True`` by default) rather than issuing an
        extra commit.

    Caveats:
        - All I/O operations run in a thread pool executor, not truly async.
        - High-concurrency scenarios should inject a bounded executor to
          prevent thread pool exhaustion.
        - Snowflake warehouse concurrency limits are not automatically
          respected — configure ``max_workers`` accordingly.
    """

    def __init__(self, *, executor: Optional[Executor] = None, **kwargs):
        """Initialize async Snowflake backend with connection configuration.

        Args:
            executor: Optional custom ``concurrent.futures.Executor`` for
                running synchronous snowflake-connector-python operations.
                If not provided, the default ``ThreadPoolExecutor`` is used.
                For production use, inject a bounded executor to prevent
                connection storms::

                    from concurrent.futures import ThreadPoolExecutor
                    backend = AsyncSnowflakeBackend(
                        executor=ThreadPoolExecutor(max_workers=10),
                        ...
                    )
            version: Expected Snowflake server version tuple.
                    Defaults to (8, 0, 0). Can be passed as 'version' in kwargs.
        """
        self._executor = executor
        version = kwargs.pop('version', None) or (8, 0, 0)

        connection_config = kwargs.get('connection_config')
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
        # Serialises connect/disconnect/reconnect/ping across tasks. Created
        # lazily: on Python 3.9 an asyncio.Lock() binds to the thread's current
        # event loop, and a backend may be constructed before one exists.
        self._connection_lock: Optional[asyncio.Lock] = None
        self._dialect_cache = None
        self._register_snowflake_adapters()

    @property
    def dialect(self) -> SnowflakeDialect:
        """Get the Snowflake dialect instance."""
        return self._dialect_instance

    @property
    def transaction_manager(self) -> AsyncSnowflakeTransactionManager:
        """Get the lazy-initialized async Snowflake transaction manager.

        Mirrors :class:`SnowflakeBackend`'s override so the async backend does
        not inherit the core mixin's abstract, ``None``-returning property.
        """
        if self._transaction_manager is None:
            self._transaction_manager = AsyncSnowflakeTransactionManager(self, self.logger)
        return self._transaction_manager

    def _lock(self) -> asyncio.Lock:
        """The connection lock, created inside the running loop."""
        if self._connection_lock is None:
            self._connection_lock = asyncio.Lock()
        return self._connection_lock

    async def connect(self) -> None:
        """Establish a connection to the Snowflake database."""
        async with self._lock():
            await self._connect_locked()

    async def _connect_locked(self) -> None:
        """Open the connection; the caller holds ``_connection_lock``."""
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

            loop = asyncio.get_event_loop()
            self._connection = await loop.run_in_executor(
                self._executor, lambda: snowflake.connector.connect(**conn_params)
            )
            self._connected = True
            self.log(logging.INFO, "Connected to Snowflake (async)")
        except Exception as e:
            raise ConnectionError(f"Failed to connect to Snowflake: {e}") from e

    async def disconnect(self) -> None:
        """Close the connection to the Snowflake database."""
        async with self._lock():
            await self._disconnect_locked()

    async def _disconnect_locked(self) -> None:
        """Close the connection; the caller holds ``_connection_lock``.

        An active transaction is rolled back first. The connection and the
        transaction manager are cleared in ``finally`` even when that rollback
        fails (the usual case when the session already died): keeping a dead
        connection installed would let the next statement run outside the
        caller's transaction.
        """
        connection = self._connection
        manager = self._transaction_manager
        if connection is None:
            self._connection = None
            self._cursor = None
            self._transaction_manager = None
            self._connected = False
            self.log(logging.DEBUG, "Disconnect called on already closed connection")
            return

        self.log(logging.INFO, "Disconnecting from Snowflake (async)")
        try:
            if manager is not None and manager.is_active:
                self.log(logging.WARNING, "Active transaction detected during disconnect, rolling back")
                try:
                    await manager.rollback()
                except Exception as exc:  # noqa: BLE001 - the close must still run
                    self.log(
                        logging.WARNING,
                        f"Rollback during disconnect failed; the transaction outcome is "
                        f"unknown and the manager is discarded: {exc}",
                    )
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(self._executor, connection.close)
        except Exception as e:
            self.log(logging.WARNING, f"Error disconnecting from Snowflake: {e}")
        finally:
            self._connection = None
            self._cursor = None
            self._transaction_manager = None
            self._connected = False

    async def ping(self, reconnect: bool = True) -> bool:
        """Check if the connection is alive.

        Raises:
            ConnectionLostError: If a reconnect is needed while a transaction
                is active. The transaction owns the connection; replacing it
                would split the caller's work across two sessions.
        """
        if self._connection is None:
            if not reconnect:
                return False
            ensure_reconnect_allowed(self, "ping")
            try:
                await self.connect()
                return True
            except ConnectionError as e:
                self.log(logging.WARNING, f"Reconnection failed during ping: {e}")
                return False
        try:
            loop = asyncio.get_event_loop()
            cursor = await loop.run_in_executor(self._executor, self._connection.cursor)
            try:
                await loop.run_in_executor(self._executor, cursor.execute, "SELECT 1")
            finally:
                cursor.close()
            return True
        except Exception as e:
            self.log(logging.WARNING, f"Snowflake connection ping failed: {e}")
            if not reconnect:
                return False
            # Raises ConnectionLostError instead of returning False when a
            # transaction owns the connection.
            if await self._reconnect():
                return True
            self.log(logging.WARNING, "Failed to reconnect")
            return False

    async def _reconnect(self) -> bool:
        """Attempt to reconnect to Snowflake.

        Raises:
            ConnectionLostError: If a transaction owns the connection.
        """
        stale = self._connection
        async with self._lock():
            # Another task may have replaced the connection while this one
            # waited for the lock; reconnecting again would kill a healthy one.
            if self._connection is not None and self._connection is not stale:
                return True
            ensure_reconnect_allowed(self, "reconnect")
            try:
                self.log(logging.INFO, "Attempting to reconnect...")
                await self._disconnect_locked()
                await self._connect_locked()
                self.log(logging.INFO, "Reconnection successful")
                return True
            except Exception as exc:
                self.log(logging.WARNING, f"Reconnection failed: {exc}")
                return False

    async def _handle_error(self, error: Exception) -> None:
        """Handle and classify a Snowflake error asynchronously.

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

    async def get_server_version(self) -> Tuple[int, ...]:
        """Get the Snowflake server version."""
        if self._server_version_cache is not None:
            return self._server_version_cache

        if self._connection:
            try:
                loop = asyncio.get_event_loop()
                cursor = await loop.run_in_executor(self._executor, self._connection.cursor)
                await loop.run_in_executor(self._executor, cursor.execute, "SELECT CURRENT_VERSION()")
                row = await loop.run_in_executor(self._executor, cursor.fetchone)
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

    async def introspect_and_adapt(self) -> None:
        """Introspect the Snowflake database and adapt type mappings."""
        pass

    async def _process_result_set(self, cursor, is_select, column_adapters=None, column_mapping=None):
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
            rows = await cursor.fetchall()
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
            self.log(logging.DEBUG, f"Error processing async result set: {str(e)}")
            raise

    def _create_introspector(self):
        """Create an AsyncSnowflakeIntrospector with a thread-pool executor."""
        from ..introspection.introspector import (
            AsyncSnowflakeIntrospector,
            _SnowflakeAsyncIntrospectorExecutor,
        )

        return AsyncSnowflakeIntrospector(self, _SnowflakeAsyncIntrospectorExecutor(self))
