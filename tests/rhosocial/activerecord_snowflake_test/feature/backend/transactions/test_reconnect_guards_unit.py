# tests/rhosocial/activerecord_snowflake_test/feature/backend/transactions/test_reconnect_guards_unit.py
"""Database-free tests for the Snowflake reconnect and disconnect guards.

The core helper under test:

- ``ensure_reconnect_allowed`` refuses to replace a connection that an active
  transaction owns (``ConnectionLostError``).

The fakes below model a session that died: every cursor operation raises a
driver error, and ``close()`` is recorded so a test can prove the old
connection was not torn down. No Snowflake account is needed.
"""

import threading
from unittest.mock import MagicMock

import pytest

from rhosocial.activerecord.backend.errors import ConnectionLostError
from rhosocial.activerecord.backend.impl.snowflake.backend.async_backend import (
    AsyncSnowflakeBackend,
)
from rhosocial.activerecord.backend.impl.snowflake.backend.backend import (
    SnowflakeBackend,
)


def _make_backend() -> SnowflakeBackend:
    """Build a sync backend without opening a connection."""
    return SnowflakeBackend(
        account="test_account",
        database="test_db",
        username="test_user",
        password="test_pass",
    )


def _make_async_backend() -> AsyncSnowflakeBackend:
    """Build an async backend without opening a connection."""
    return AsyncSnowflakeBackend(
        account="test_account",
        database="test_db",
        username="test_user",
        password="test_pass",
    )


class _DeadCursor:
    """Sync cursor whose every statement fails like a dead session."""

    def __init__(self, error: Exception):
        self.error = error
        self.closed = False

    def execute(self, *args):
        raise self.error

    def close(self):
        self.closed = True


class _DeadConnection:
    """Sync connection that no longer answers."""

    def __init__(self, error: Exception = None):
        self.error = error or RuntimeError("session is gone")
        self.closed = False

    def cursor(self):
        return _DeadCursor(self.error)

    def close(self):
        self.closed = True


class _LiveCursor:
    def __init__(self):
        self.closed = False

    def execute(self, *args):
        pass

    def close(self):
        self.closed = True


class _LiveConnection:
    def __init__(self):
        self.closed = False

    def cursor(self):
        return _LiveCursor()

    def close(self):
        self.closed = True


class _Manager:
    """Transaction manager double with an explicit active flag."""

    def __init__(self, is_active: bool = False, rollback_error: Exception = None):
        self.is_active = is_active
        self.rollback_error = rollback_error
        self.rollback_calls = 0

    def rollback(self):
        self.rollback_calls += 1
        if self.rollback_error is not None:
            raise self.rollback_error


class _AsyncManager(_Manager):
    async def rollback(self):
        self.rollback_calls += 1
        if self.rollback_error is not None:
            raise self.rollback_error


class TestSyncReconnectGuard:
    """The sync backend must never replace a transaction's connection."""

    def test_connection_lock_is_reentrant(self):
        backend = _make_backend()
        with backend._connection_lock:
            with backend._connection_lock:
                pass

    def test_connect_is_idempotent(self):
        backend = _make_backend()
        connection = _LiveConnection()
        backend._connection = connection

        backend.connect()

        assert backend._connection is connection

    def test_ping_without_connection_and_no_reconnect_returns_false(self):
        backend = _make_backend()

        assert backend.ping(reconnect=False) is False
        assert backend._connection is None

    def test_ping_refuses_reconnect_inside_transaction(self):
        backend = _make_backend()
        connection = _DeadConnection()
        backend._connection = connection
        backend._transaction_manager = _Manager(is_active=True)

        with pytest.raises(ConnectionLostError):
            backend.ping(reconnect=True)

        # The dead connection is still installed: replacing it would split
        # the caller's transaction across two sessions.
        assert backend._connection is connection
        assert connection.closed is False

    def test_ping_refuses_reconnect_without_connection_inside_transaction(self):
        backend = _make_backend()
        backend._transaction_manager = _Manager(is_active=True)

        with pytest.raises(ConnectionLostError):
            backend.ping(reconnect=True)

        assert backend._connection is None

    def test_ping_reconnects_when_idle(self):
        backend = _make_backend()
        backend._connection = _DeadConnection()
        live = _LiveConnection()

        def fake_reconnect():
            backend._connection = live
            return True

        backend._reconnect = fake_reconnect

        assert backend.ping(reconnect=True) is True
        assert backend._connection is live

    def test_ping_returns_false_when_idle_reconnect_fails(self):
        backend = _make_backend()
        backend._connection = _DeadConnection()
        backend._reconnect = MagicMock(return_value=False)

        assert backend.ping(reconnect=True) is False

    def test_disconnect_rolls_back_and_clears_after_rollback_failure(self):
        backend = _make_backend()
        connection = _DeadConnection()
        manager = _Manager(is_active=True, rollback_error=RuntimeError("session is gone"))
        backend._connection = connection
        backend._transaction_manager = manager

        backend.disconnect()

        assert manager.rollback_calls == 1
        assert connection.closed is True
        assert backend._connection is None
        assert backend._transaction_manager is None
        assert backend._cursor is None

    def test_disconnect_without_connection_clears_state(self):
        backend = _make_backend()
        backend._transaction_manager = _Manager(is_active=False)
        backend._cursor = object()

        backend.disconnect()

        assert backend._transaction_manager is None
        assert backend._cursor is None


class TestAsyncReconnectGuard:
    """Async counterpart of the reconnect guard."""

    async def test_lock_is_created_lazily(self):
        backend = _make_async_backend()
        assert backend._connection_lock is None

        await backend.disconnect()

        assert backend._connection_lock is not None

    async def test_ping_refuses_reconnect_inside_transaction(self):
        backend = _make_async_backend()
        connection = _DeadConnection()
        backend._connection = connection
        backend._transaction_manager = _AsyncManager(is_active=True)

        with pytest.raises(ConnectionLostError):
            await backend.ping(reconnect=True)

        assert backend._connection is connection
        assert connection.closed is False

    async def test_ping_reconnects_when_idle(self):
        backend = _make_async_backend()
        backend._connection = _DeadConnection()
        live = _LiveConnection()

        async def fake_reconnect():
            backend._connection = live
            return True

        backend._reconnect = fake_reconnect

        assert await backend.ping(reconnect=True) is True
        assert backend._connection is live

    async def test_disconnect_rolls_back_and_clears_after_rollback_failure(self):
        backend = _make_async_backend()
        connection = _DeadConnection()
        manager = _AsyncManager(is_active=True, rollback_error=RuntimeError("session is gone"))
        backend._connection = connection
        backend._transaction_manager = manager

        await backend.disconnect()

        assert manager.rollback_calls == 1
        assert connection.closed is True
        assert backend._connection is None
        assert backend._transaction_manager is None
        assert backend._cursor is None

    async def test_connect_is_idempotent(self):
        backend = _make_async_backend()
        connection = _LiveConnection()
        backend._connection = connection

        await backend.connect()

        assert backend._connection is connection


class TestLockType:
    """The sync lock must be a re-entrant thread lock."""

    def test_sync_lock_is_reentrant(self):
        backend = _make_backend()
        assert isinstance(backend._connection_lock, type(threading.RLock()))
