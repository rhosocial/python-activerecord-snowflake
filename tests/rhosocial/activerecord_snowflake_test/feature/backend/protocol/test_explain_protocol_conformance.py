# tests/rhosocial/activerecord_snowflake_test/feature/backend/protocol/test_explain_protocol_conformance.py
"""The Snowflake backends satisfy the EXPLAIN protocols they advertise.

The dialect has always answered ``supports_explain()`` and
``supports_explain_plan()`` True. Before this contract existed, neither backend
carried ``explain()``, so ``isinstance(backend, SyncExplainBackendProtocol)``
was False while the capability said the feature worked -- a probe the library
did not honour. These tests pin the honoured state, and pin how the two tracks
stay independent: each backend's parse override is its own class's, and the
async path awaits the async backend's own ``fetch_all()`` instead of routing
through the synchronous one.

Offline throughout: ``fetch_all()`` is replaced on the instance, so no
connector is imported and no account is contacted. The live execution of one
``EXPLAIN`` is CI's job (a real account), because the local fakesnow emulator
cannot parse ``EXPLAIN``.
"""

import inspect

import pytest
from rhosocial.activerecord.backend.explain import (
    AsyncExplainBackendProtocol,
    SyncExplainBackendProtocol,
)
from rhosocial.activerecord.backend.expression import (
    Column,
    QueryStatement,
)
from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.expression.statements import (
    ExplainFormat,
    ExplainOptions,
)

from rhosocial.activerecord.backend.impl.snowflake.backend import SnowflakeBackend
from rhosocial.activerecord.backend.impl.snowflake.backend.async_backend import (
    AsyncSnowflakeBackend,
)
from rhosocial.activerecord.backend.impl.snowflake.explain import (
    AsyncSnowflakeExplainBackendMixin,
    SnowflakeExplainBackendMixin,
    SnowflakeExplainFormat,
    SnowflakeExplainResult,
)

#: The default TABULAR plan row, in the pipeline's lower-cased spelling.
PLAN_ROWS = [
    {
        "step": 1,
        "id": 0,
        "parentoperators": "[]",
        "operation": "TableScan",
        "objects": "DB.S.T",
        "alias": "T",
        "expressions": "[]",
        "partitionstotal": 8,
        "partitionsassigned": 2,
        "bytesassigned": 2048,
    }
]


@pytest.fixture
def sync_backend():
    return SnowflakeBackend(version=(8, 0, 0))


@pytest.fixture
def async_backend():
    return AsyncSnowflakeBackend(version=(8, 0, 0))


def _select(backend):
    return QueryStatement(
        backend.dialect,
        select=[Column(backend.dialect, "id")],
        from_=Table(backend.dialect, "users"),
    )


class TestProtocolConformance:
    """A True capability is now backed by a callable ``explain()``."""

    def test_sync_backend_satisfies_its_protocol(self, sync_backend):
        assert isinstance(sync_backend, SyncExplainBackendProtocol)
        assert callable(sync_backend.explain)

    def test_async_backend_satisfies_its_protocol(self, async_backend):
        assert isinstance(async_backend, AsyncExplainBackendProtocol)
        assert callable(async_backend.explain)

    def test_the_sync_track_is_not_a_coroutine(self):
        assert inspect.iscoroutinefunction(SnowflakeBackend.explain) is False

    def test_the_async_track_is_a_coroutine(self):
        assert inspect.iscoroutinefunction(AsyncSnowflakeBackend.explain) is True

    def test_each_track_owns_its_parse_override(self, sync_backend, async_backend):
        """The override comes from each track's own mixin, not the core default.

        That is how the tracks stay independent: neither class inherits the
        other's parse method, and neither falls back to the untyped default the
        core mixin's shared base would otherwise supply.
        """
        sync_owner = type(sync_backend)._parse_explain_result.__qualname__
        async_owner = type(async_backend)._parse_explain_result.__qualname__

        assert sync_owner.startswith(SnowflakeExplainBackendMixin.__name__ + ".")
        assert async_owner.startswith(AsyncSnowflakeExplainBackendMixin.__name__ + ".")

    def test_the_two_mixins_are_separate_classes(self):
        """One class per core track; neither is layered on the other."""
        assert SnowflakeExplainBackendMixin is not AsyncSnowflakeExplainBackendMixin
        assert not issubclass(SnowflakeExplainBackendMixin, AsyncSnowflakeExplainBackendMixin)
        assert not issubclass(AsyncSnowflakeExplainBackendMixin, SnowflakeExplainBackendMixin)

    def test_the_backend_advertises_what_it_now_implements(self, sync_backend):
        dialect = sync_backend.dialect
        assert dialect.supports_explain() is True
        assert dialect.supports_explain_plan() is True


class TestSyncExplainWiring:
    """``explain()`` builds the dialect's SQL, fetches, and types the result."""

    def test_a_bare_explain_returns_typed_tabular_rows(self, monkeypatch, sync_backend):
        executed = []

        def fetch_all(sql, params=None):
            executed.append((sql, params))
            return PLAN_ROWS

        monkeypatch.setattr(sync_backend, "fetch_all", fetch_all)

        result = sync_backend.explain(_select(sync_backend))

        assert executed == [('EXPLAIN SELECT "id" FROM "users"', ())]
        assert isinstance(result, SnowflakeExplainResult)
        assert result.format is SnowflakeExplainFormat.TABULAR
        assert result.rows[0].operation == "TableScan"
        assert result.rows[0].partitions_assigned == 2

    def test_the_text_format_is_rendered_with_its_using_clause(self, monkeypatch, sync_backend):
        """TEXT is not the default, so the SQL must say ``USING TEXT``."""
        executed = []
        monkeypatch.setattr(
            sync_backend,
            "fetch_all",
            lambda sql, params=None: executed.append(sql) or [{"content": "plan"}],
        )

        result = sync_backend.explain(
            _select(sync_backend), ExplainOptions(format=ExplainFormat.TEXT)
        )

        assert executed == ['EXPLAIN USING TEXT SELECT "id" FROM "users"']
        assert result.format is SnowflakeExplainFormat.TEXT
        assert result.content == "plan"


class TestAsyncExplainWiring:
    """The async track awaits its own ``fetch_all()``; it never calls the sync one."""

    async def test_an_async_explain_returns_typed_tabular_rows(self, monkeypatch, async_backend):
        executed = []

        async def fetch_all(sql, params=None):
            executed.append((sql, params))
            return PLAN_ROWS

        monkeypatch.setattr(async_backend, "fetch_all", fetch_all)

        result = await async_backend.explain(_select(async_backend))

        assert executed == [('EXPLAIN SELECT "id" FROM "users"', ())]
        assert isinstance(result, SnowflakeExplainResult)
        assert result.rows[0].operation == "TableScan"

    async def test_an_async_json_explain_keeps_the_document(self, monkeypatch, async_backend):
        document = '{"GlobalStats":{}}'

        async def fetch_all(sql, params=None):
            return [{"content": document}]

        monkeypatch.setattr(async_backend, "fetch_all", fetch_all)

        result = await async_backend.explain(
            _select(async_backend), ExplainOptions(format=ExplainFormat.JSON)
        )

        assert result.format is SnowflakeExplainFormat.JSON
        assert result.content == document


class TestNoIndexUsageApi:
    """No index verdict is exposed, on the result type or on a backend."""

    @pytest.mark.parametrize(
        "name",
        ["analyze_index_usage", "is_full_scan", "is_index_used", "is_covering_index"],
    )
    def test_neither_backend_offers_it(self, sync_backend, async_backend, name):
        assert not hasattr(sync_backend, name)
        assert not hasattr(async_backend, name)
        assert not hasattr(SnowflakeExplainResult, name)
