# tests/rhosocial/activerecord_snowflake_test/feature/backend/transactions/test_isolation_level_capability.py
"""Snowflake claims one isolation level explicitly: READ COMMITTED.

Snowflake documents READ COMMITTED as the only isolation level currently
supported for tables, so that is the level every transaction already gets.
Neither ``BEGIN`` nor a ``SET TRANSACTION`` statement can request another
level: ``BEGIN``'s grammar has no transaction characteristics, and Snowflake
has no ``SET TRANSACTION`` statement. The dialect answers ``False`` on the four
per-level switches for the other levels, inherits the generic ``True`` for
READ COMMITTED, and the derived suggestion therefore lists only
``(READ_COMMITTED,)``. The manager consults that verdict and refuses an
unsupported request with ``UnsupportedIsolationLevelError`` instead of
silently ignoring the level it was given.

https://docs.snowflake.com/en/sql-reference/transactions
https://docs.snowflake.com/en/sql-reference/sql/begin

Not server-verified: this machine has no Snowflake account and CI has none.
The local emulator (fakesnow) accepts the driver traffic this backend sends,
but it does not model Snowflake's isolation-level restriction, so it cannot
demonstrate what the server would do with another level. Every expectation
here is pinned to the documentation above.
"""

import pytest

from rhosocial.activerecord.backend.errors import UnsupportedIsolationLevelError
from rhosocial.activerecord.backend.impl.snowflake.dialect import SnowflakeDialect
from rhosocial.activerecord.backend.impl.snowflake.mixins import (
    SnowflakeTransactionMixin,
)
from rhosocial.activerecord.backend.impl.snowflake.transaction import (
    SnowflakeTransactionManager,
)
from rhosocial.activerecord.backend.transaction import IsolationLevel

ALL_LEVELS = tuple(IsolationLevel)
UNSUPPORTED_LEVELS = tuple(
    level for level in IsolationLevel if level is not IsolationLevel.READ_COMMITTED
)

#: The four switches this dialect overrides; READ COMMITTED inherits ``True``.
DECLINED_SWITCHES = (
    ("supports_isolation_level_read_uncommitted", IsolationLevel.READ_UNCOMMITTED),
    ("supports_isolation_level_repeatable_read", IsolationLevel.REPEATABLE_READ),
    ("supports_isolation_level_serializable", IsolationLevel.SERIALIZABLE),
    ("supports_isolation_level_snapshot", IsolationLevel.SNAPSHOT),
)


class _RecordingBackend:
    """Minimal backend: the manager needs a dialect and an execute sink."""

    dialect = SnowflakeDialect()

    def __init__(self):
        self.calls = []

    def execute(self, sql, params=None):
        self.calls.append((sql, tuple(params or ())))


class TestDialectClaimsOneLevel:
    """The per-level switches and the set derived from them."""

    @pytest.mark.parametrize(
        "name, level",
        DECLINED_SWITCHES,
        ids=lambda value: value.name if isinstance(value, IsolationLevel) else value,
    )
    def test_declined_switch_is_declared_and_false(self, name, level):
        assert (
            name in SnowflakeTransactionMixin.__dict__
        ), f"{name} must be declared by this backend, not inherited"
        assert getattr(SnowflakeDialect(), name)() is False, level

    def test_read_committed_inherits_true(self):
        """READ COMMITTED needs no override: the generic switch already answers True."""
        assert "supports_isolation_level_read_committed" not in SnowflakeTransactionMixin.__dict__
        assert SnowflakeDialect().supports_isolation_level_read_committed() is True

    def test_the_five_switches_account_for_every_level(self):
        d = SnowflakeDialect()
        answers = {
            IsolationLevel.READ_UNCOMMITTED: d.supports_isolation_level_read_uncommitted(),
            IsolationLevel.READ_COMMITTED: d.supports_isolation_level_read_committed(),
            IsolationLevel.REPEATABLE_READ: d.supports_isolation_level_repeatable_read(),
            IsolationLevel.SERIALIZABLE: d.supports_isolation_level_serializable(),
            IsolationLevel.SNAPSHOT: d.supports_isolation_level_snapshot(),
        }
        assert set(answers) == set(ALL_LEVELS)
        assert answers == {level: level is IsolationLevel.READ_COMMITTED for level in ALL_LEVELS}

    def test_the_derived_suggestion_lists_only_read_committed(self):
        suggestion = SnowflakeDialect().suggest_isolation_levels()
        assert suggestion.levels == (IsolationLevel.READ_COMMITTED,)
        assert suggestion.verdict(IsolationLevel.READ_COMMITTED) == "listed"
        for level in UNSUPPORTED_LEVELS:
            assert suggestion.verdict(level) == "unlisted", level


class TestManagerAppliesTheVerdict:
    """The shared manager validation turns the suggestion verdict into a refusal."""

    def test_setter_records_read_committed(self):
        manager = SnowflakeTransactionManager(_RecordingBackend())
        manager.isolation_level = IsolationLevel.READ_COMMITTED
        assert manager.isolation_level is IsolationLevel.READ_COMMITTED

    def test_setter_refuses_snapshot_and_keeps_the_previous_level(self):
        manager = SnowflakeTransactionManager(_RecordingBackend())
        manager.isolation_level = IsolationLevel.READ_COMMITTED

        with pytest.raises(UnsupportedIsolationLevelError) as info:
            manager.isolation_level = IsolationLevel.SNAPSHOT

        assert info.value.isolation_level == "SNAPSHOT"
        assert info.value.backend == SnowflakeDialect.__name__
        assert manager.isolation_level is IsolationLevel.READ_COMMITTED

    @pytest.mark.parametrize("level", UNSUPPORTED_LEVELS, ids=lambda level: level.name)
    def test_setter_refuses_every_unclaimed_level(self, level):
        manager = SnowflakeTransactionManager(_RecordingBackend())
        with pytest.raises(UnsupportedIsolationLevelError) as info:
            manager.isolation_level = level
        assert info.value.isolation_level == level.name
        assert manager.isolation_level is None
