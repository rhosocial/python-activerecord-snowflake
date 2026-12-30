# src/rhosocial/activerecord/backend/impl/snowflake/async_transaction.py
"""Snowflake asynchronous transaction manager implementation.

EXPERIMENTAL — DO NOT USE IN PRODUCTION. snowflake-connector-python has no
native async API; this class wraps synchronous transaction calls in a thread
pool and is kept only for API parity. Use the synchronous transaction manager
instead.

This module provides async transaction management for the Snowflake backend.
Snowflake only supports READ COMMITTED isolation level.
"""
from typing import TYPE_CHECKING

from rhosocial.activerecord.backend.transaction import AsyncTransactionManager
from .mixins import SnowflakeTransactionMixin

if TYPE_CHECKING:
    from .backend.async_backend import AsyncSnowflakeBackend


class AsyncSnowflakeTransactionManager(SnowflakeTransactionMixin, AsyncTransactionManager):
    """Snowflake asynchronous transaction manager implementation.

    Snowflake only supports READ COMMITTED isolation level, so
    SET TRANSACTION ISOLATION LEVEL is not needed. This class
    uses a simple BEGIN/COMMIT/ROLLBACK flow.

    Non-I/O methods (_ISOLATION_LEVELS, _format_set_isolation_sql)
    are inherited from SnowflakeTransactionMixin.
    """

    def __init__(self, backend: "AsyncSnowflakeBackend", logger=None):
        """Initialize async Snowflake transaction manager.

        Args:
            backend: AsyncSnowflakeBackend instance.
            logger: Optional logger instance.
        """
        super().__init__(backend, logger)

    async def _do_begin(self) -> None:
        """Begin a new transaction asynchronously.

        Snowflake uses BEGIN (or START TRANSACTION) to begin a transaction.
        No isolation level setting is needed since Snowflake only supports
        READ COMMITTED.
        """
        sql, params = self._format_begin_sql()
        # The backend execution path owns the canonical DEBUG SQL record.
        await self._backend.execute(sql, params)

    async def supports_savepoint(self) -> bool:
        """Async counterpart of the sync capability probe."""
        return self._backend.dialect.supports_savepoint()
