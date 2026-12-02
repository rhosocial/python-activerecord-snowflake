# tests/rhosocial/activerecord_snowflake_test/feature/backend/construct/cli/test_status_cli.py
"""Offline tests for ``status`` and the Snowflake status introspector.

Nothing here opens a connection or imports a driver. The backend is a stub, the
executor is a table of fabricated rows, and the CLI tests assert the five
output shapes and the sync/async dispatch. The SQL is pinned to the rendered
text so a builder change is visible, but no statement was run against a
Snowflake account -- this repository has none.
"""

import argparse
import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from rhosocial.activerecord.backend.errors import ConnectionError, QueryError
from rhosocial.activerecord.backend.introspection.status import (
    ConnectionInfo,
    DatabaseBriefInfo,
    ServerOverview,
    SessionInfo,
    StatusCategory,
    StatusItem,
    StorageInfo,
    UserInfo,
)
from support.rich_env import no_rich

from rhosocial.activerecord.backend.impl.snowflake.cli import output as cli_output
from rhosocial.activerecord.backend.impl.snowflake.cli import status as mod
from rhosocial.activerecord.backend.impl.snowflake.dialect import SnowflakeDialect
from rhosocial.activerecord.backend.impl.snowflake.introspection import (
    AsyncSnowflakeIntrospector,
    SnowflakeIntrospector,
)
from rhosocial.activerecord.backend.impl.snowflake.introspection.status_introspector import (
    AsyncSnowflakeStatusIntrospector,
    SnowflakeStatusIntrospector,
)

# ================================================================== #
# CLI parser
# ================================================================== #


def build_parser():
    top = argparse.ArgumentParser()
    subparsers = top.add_subparsers(dest="command")
    mod.create_parser(subparsers)
    return top


def parse(*argv):
    return build_parser().parse_args(["status", *argv])


@no_rich
class TestCreateParser:
    def test_defaults_to_all(self):
        args = parse()
        assert args.type == "all"
        assert args.output == "table"
        assert args.verbose == 0
        assert args.rich_ascii is False
        assert args.is_async is False

    @pytest.mark.parametrize("status_type", mod.STATUS_TYPES)
    def test_every_advertised_type_parses(self, status_type):
        assert parse(status_type).type == status_type

    def test_type_choices_are_the_five_views(self):
        top = build_parser()
        subparsers = next(
            action for action in top._actions if isinstance(action, argparse._SubParsersAction)
        )
        subparser = subparsers.choices["status"]
        action = next(a for a in subparser._actions if a.dest == "type")
        assert action.choices == mod.STATUS_TYPES

    def test_an_unknown_type_exits_two(self, capsys):
        with pytest.raises(SystemExit) as exc:
            build_parser().parse_args(["status", "session"])
        assert exc.value.code == 2
        assert "invalid choice" in capsys.readouterr().err

    @pytest.mark.parametrize("fmt", cli_output.OUTPUT_CHOICES)
    def test_output_choices_parse(self, fmt):
        assert parse("all", "-o", fmt).output == fmt

    def test_verbose_and_rich_flags(self):
        args = parse("all", "-vv", "--rich-ascii")
        assert args.verbose == 2
        assert args.rich_ascii is True

    @pytest.mark.parametrize("flag", ["--async", "--use-async"])
    def test_both_thread_pool_spellings_set_the_flag(self, flag):
        assert parse("all", flag).is_async is True

    def test_help_lists_the_examples(self, capsys):
        with pytest.raises(SystemExit):
            build_parser().parse_args(["status", "--help"])
        out = capsys.readouterr().out
        for status_type in mod.STATUS_TYPES:
            assert status_type in out
        assert "Examples:" in out


# ================================================================== #
# Stubs
# ================================================================== #


class _StubStatus:
    """Records each call and returns a declared result."""

    def __init__(self, **results):
        self.results = results
        self.calls = []

    def __getattr__(self, name):
        def call(*args, **kwargs):
            self.calls.append((name, args, kwargs))
            if name in self.results and isinstance(self.results[name], Exception):
                raise self.results[name]
            return self.results.get(name, [])

        return call


def make_backend(status=None, connected=True):
    backend = MagicMock()
    backend.introspector.status = status or _StubStatus()
    backend._connection = object() if connected else None
    return backend


def make_provider():
    return MagicMock()


def make_status():
    return ServerOverview(
        server_version="8.0.0",
        server_vendor="Snowflake",
        server_name="acct",
        session=SessionInfo(
            user="ADMIN",
            database="ANALYTICS",
            schema="PUBLIC",
            extra={"role": "SYSADMIN", "warehouse": "WH"},
        ),
        configuration=[
            StatusItem(name="TIMEZONE", value="UTC", category=StatusCategory.CONFIGURATION)
        ],
        performance=[
            StatusItem(
                name="WH",
                value="STARTED",
                category=StatusCategory.PERFORMANCE,
                extra={"size": "X-Small", "auto_suspend": 60},
            )
        ],
        connections=ConnectionInfo(extra={"note": "no limit"}),
        storage=StorageInfo(total_size_bytes=2048, extra={"database": "ANALYTICS"}),
        databases=[DatabaseBriefInfo(name="ANALYTICS", owner="ADMIN")],
        users=[UserInfo(name="ADMIN")],
    )


# ================================================================== #
# handle() dispatch
# ================================================================== #


class TestHandleDispatch:
    def _args(self, **overrides):
        values = dict(
            output="table",
            rich_ascii=True,
            account="acct",
            database=None,
            type="all",
            is_async=False,
        )
        values.update(overrides)
        return argparse.Namespace(**values)

    def test_sync_path_builds_backend_and_calls_the_sync_handler(self):
        args = self._args()
        backend = MagicMock()
        provider = MagicMock()
        seen = {}

        def fake_sync(a, b, c):
            seen["args"] = (a, b, c)

        with patch.object(mod, "create_provider", return_value=provider) as cp, patch.object(
            mod, "resolve_connection_config_from_args", return_value="CFG"
        ) as resolve, patch.object(
            mod, "SnowflakeBackend", return_value=backend
        ) as factory, patch.object(
            mod, "_handle_status_sync", side_effect=fake_sync
        ):
            mod.handle(args)

        cp.assert_called_once_with("table", ascii_borders=True)
        resolve.assert_called_once_with(args)
        factory.assert_called_once_with(connection_config="CFG")
        assert seen["args"] == (args, backend, provider)

    def test_the_thread_pool_path_builds_the_backend(self):
        args = self._args(is_async=True)
        backend = MagicMock()
        provider = MagicMock()
        with patch.object(mod, "create_provider", return_value=provider), patch.object(
            mod, "resolve_connection_config_from_args", return_value="CFG"
        ), patch.object(
            mod, "AsyncSnowflakeBackend", return_value=backend
        ) as factory, patch.object(
            mod, "_handle_status_async", new=MagicMock()
        ) as handler, patch.object(
            mod, "asyncio"
        ) as asyncio_mod:
            mod.handle(args)

        factory.assert_called_once_with(connection_config="CFG")
        asyncio_mod.run.assert_called_once()
        handler.assert_called_once_with(args, backend, provider)


# ================================================================== #
# Five synchronous output branches
# ================================================================== #


@no_rich
class TestSyncBranches:
    def test_all_prints_the_overview_json(self, capsys):
        backend = make_backend(_StubStatus(get_overview=make_status()))
        mod._handle_status_sync(parse("all", "-o", "json"), backend, make_provider())

        payload = json.loads(capsys.readouterr().out)
        assert payload["server_version"] == "8.0.0"
        assert payload["server_vendor"] == "Snowflake"
        assert payload["session"]["user"] == "ADMIN"
        assert payload["configuration"][0]["name"] == "TIMEZONE"
        assert payload["configuration"][0]["category"] == "configuration"
        assert payload["performance"][0]["extra"]["size"] == "X-Small"
        assert payload["storage"]["total_size_bytes"] == 2048
        assert payload["databases"][0]["name"] == "ANALYTICS"

    def test_all_csv_falls_back_to_json(self, capsys):
        backend = make_backend(_StubStatus(get_overview=make_status()))
        mod._handle_status_sync(parse("all", "-o", "csv"), backend, make_provider())
        json.loads(capsys.readouterr().out)

    def test_config_asks_for_configuration_and_titles_it(self):
        item = StatusItem(name="TIMEZONE", value="UTC", category=StatusCategory.CONFIGURATION)
        backend = make_backend(_StubStatus(list_configuration=[item]))
        provider = make_provider()

        mod._handle_status_sync(parse("config", "-o", "json"), backend, provider)

        assert backend.introspector.status.calls == [
            ("list_configuration", (StatusCategory.CONFIGURATION,), {})
        ]
        data = provider.display_results.call_args.args[0]
        assert data[0]["name"] == "TIMEZONE"
        assert data[0]["category"] == "configuration"
        assert provider.display_results.call_args.kwargs["title"] == "Configuration"

    def test_performance_asks_the_warehouse_family(self):
        item = StatusItem(
            name="WH",
            value="STARTED",
            category=StatusCategory.PERFORMANCE,
            extra={"size": "X-Small"},
        )
        backend = make_backend(_StubStatus(list_performance_metrics=[item]))
        provider = make_provider()

        mod._handle_status_sync(parse("performance"), backend, provider)

        assert backend.introspector.status.calls == [
            ("list_performance_metrics", (StatusCategory.PERFORMANCE,), {})
        ]
        assert provider.display_results.call_args.args[0][0]["value"] == "STARTED"
        assert provider.display_results.call_args.kwargs["title"] == "Performance"

    def test_storage_prints_one_record(self):
        storage = StorageInfo(total_size_bytes=1024, extra={"database": "ANALYTICS"})
        backend = make_backend(_StubStatus(get_storage_info=storage))
        provider = make_provider()

        mod._handle_status_sync(parse("storage"), backend, provider)

        data = provider.display_results.call_args.args[0]
        assert data[0]["total_size_bytes"] == 1024
        assert data[0]["extra"]["database"] == "ANALYTICS"
        assert provider.display_results.call_args.kwargs["title"] == "Storage"

    def test_databases_lists_the_visible_databases(self):
        backend = make_backend(
            _StubStatus(
                list_databases=[
                    DatabaseBriefInfo(
                        name="ANALYTICS",
                        owner="ADMIN",
                        extra={"is_current": True},
                    )
                ]
            )
        )
        provider = make_provider()

        mod._handle_status_sync(parse("databases"), backend, provider)

        assert provider.display_results.call_args.args[0][0]["extra"]["is_current"] is True
        assert provider.display_results.call_args.kwargs["title"] == "Databases"


# ================================================================== #
# Errors and connection cleanup
# ================================================================== #


@no_rich
class TestSyncErrorHandling:
    def test_connection_error_uses_the_provider_and_exits_one(self):
        backend = make_backend()
        backend.connect.side_effect = ConnectionError("390100")
        provider = make_provider()
        with pytest.raises(SystemExit) as exc:
            mod._handle_status_sync(parse("all"), backend, provider)
        assert exc.value.code == 1
        provider.display_connection_error.assert_called_once()

    def test_query_error_uses_the_provider_and_exits_one(self):
        backend = make_backend(_StubStatus(get_overview=QueryError("002003")))
        provider = make_provider()
        with pytest.raises(SystemExit) as exc:
            mod._handle_status_sync(parse("all"), backend, provider)
        assert exc.value.code == 1
        provider.display_query_error.assert_called_once()

    def test_unexpected_error_is_written_to_stderr(self, capsys):
        backend = make_backend(_StubStatus(get_overview=RuntimeError("boom")))
        with pytest.raises(SystemExit) as exc:
            mod._handle_status_sync(parse("all"), backend, make_provider())
        assert exc.value.code == 1
        assert "Error: boom" in capsys.readouterr().err

    def test_a_live_connection_is_always_disconnected(self):
        backend = make_backend(_StubStatus(get_overview=RuntimeError("boom")))
        with pytest.raises(SystemExit):
            mod._handle_status_sync(parse("all"), backend, make_provider())
        backend.disconnect.assert_called_once()

    def test_no_connection_means_no_disconnect(self):
        backend = make_backend(connected=False)
        mod._handle_status_sync(parse("config"), backend, make_provider())
        backend.disconnect.assert_not_called()


# ================================================================== #
# Asynchronous dispatch body
# ================================================================== #


@no_rich
class TestAsyncBranches:
    async def test_all_awaits_the_overview(self):
        backend = make_backend()
        backend.connect = AsyncMock()
        backend.disconnect = AsyncMock()
        backend.introspector.status = MagicMock()
        backend.introspector.status.get_overview = AsyncMock(return_value=make_status())
        provider = make_provider()

        await mod._handle_status_async(parse("all", "-o", "json"), backend, provider)

        backend.introspector.status.get_overview.assert_awaited_once()
        provider.display_results.assert_not_called()

    async def test_performance_awaits_the_warehouse_family(self):
        item = StatusItem(name="WH", value="STARTED", category=StatusCategory.PERFORMANCE)
        backend = make_backend()
        backend.connect = AsyncMock()
        backend.disconnect = AsyncMock()
        backend.introspector.status = MagicMock()
        backend.introspector.status.list_performance_metrics = AsyncMock(return_value=[item])
        provider = make_provider()

        await mod._handle_status_async(parse("performance"), backend, provider)

        backend.introspector.status.list_performance_metrics.assert_awaited_once_with(
            StatusCategory.PERFORMANCE
        )
        assert provider.display_results.call_args.args[0][0]["value"] == "STARTED"


# ================================================================== #
# Status introspector: SQL builders and fabricated-row parsing
# ================================================================== #


class _FakeExecutor:
    """A table of SQL -> rows; records every statement it was handed."""

    def __init__(self):
        self.responses = {}
        self.calls = []

    def execute(self, sql, params=()):
        self.calls.append(sql)
        value = self.responses.get(sql, [])
        if isinstance(value, Exception):
            raise value
        return value


class _AsyncFakeExecutor(_FakeExecutor):
    async def execute(self, sql, params=()):
        return super().execute(sql, params)


class _FakeBackend:
    """The two facts the status introspector reads from a backend."""

    dialect = SnowflakeDialect()
    config = type("_Config", (), {"account": "acct"})()

    def get_server_version(self):
        return (8, 0, 0)


class _AsyncFakeBackend(_FakeBackend):
    async def get_server_version(self):
        return (8, 0, 0)


def _probe(cls=SnowflakeStatusIntrospector, backend=None, executor=None):
    return cls(backend or _FakeBackend(), executor or _FakeExecutor())


@no_rich
class TestSqlBuilders:
    def test_parameters_is_show_parameters_in_account(self):
        assert _probe()._parameters_sql() == ("SHOW PARAMETERS IN ACCOUNT", ())

    def test_warehouses_reuses_the_introspection_statement(self):
        assert _probe()._warehouses_sql() == ("SHOW WAREHOUSES", ())

    def test_databases_and_users_are_show_commands(self):
        probe = _probe()
        assert probe._databases_sql() == ("SHOW DATABASES", ())
        assert probe._users_sql() == ("SHOW USERS", ())

    def test_session_reads_the_context_functions_without_a_from(self):
        sql, params = _probe()._session_sql()
        assert sql.startswith("SELECT ")
        assert " FROM " not in sql
        for function in (
            "CURRENT_USER()",
            "CURRENT_ROLE()",
            "CURRENT_DATABASE()",
            "CURRENT_SCHEMA()",
            "CURRENT_WAREHOUSE()",
            "CURRENT_VERSION()",
        ):
            assert function in sql
        assert params == ()

    def test_storage_sums_active_bytes_over_the_database_view(self):
        sql, params = _probe()._storage_sql()
        assert 'SUM(m.ACTIVE_BYTES) AS "ACTIVE_BYTES"' in sql
        assert 'COUNT(*) AS "VISIBLE_ROWS"' in sql
        assert "FROM INFORMATION_SCHEMA.TABLE_STORAGE_METRICS AS m" in sql
        assert params == ()


@no_rich
class TestParsers:
    _METHODS = {
        "parameters": "list_configuration",
        "warehouses": "list_performance_metrics",
        "databases": "list_databases",
        "users": "list_users",
    }

    def _run(self, method, rows):
        probe = _probe()
        executor = probe._executor
        sql, params = getattr(probe, f"_{method}_sql")()
        executor.responses[sql] = rows
        return getattr(probe, self._METHODS[method])()

    def test_parameters_map_key_value_default_level_and_type(self):
        items = self._run(
            "parameters",
            [
                {
                    "key": "TIMEZONE",
                    "value": "UTC",
                    "default": "America/Los_Angeles",
                    "level": "ACCOUNT",
                    "description": "Session time zone",
                    "type": "STRING",
                }
            ],
        )
        assert len(items) == 1
        item = items[0]
        assert item.name == "TIMEZONE"
        assert item.value == "UTC"
        assert item.default_value == "America/Los_Angeles"
        assert item.category == StatusCategory.CONFIGURATION
        assert item.description == "Session time zone"
        assert item.extra == {"level": "ACCOUNT", "type": "STRING"}

    def test_parameters_accept_upper_case_keys(self):
        items = self._run(
            "parameters",
            [{"KEY": "ROWS_PER_RESULTSET", "VALUE": "0", "LEVEL": "ACCOUNT"}],
        )
        assert items[0].name == "ROWS_PER_RESULTSET"
        assert items[0].extra["level"] == "ACCOUNT"

    def test_parameters_category_filter_returns_nothing_for_other_families(self):
        assert _probe().list_configuration(StatusCategory.PERFORMANCE) == []

    def test_warehouses_are_one_item_each_with_compute_extras(self):
        items = self._run(
            "warehouses",
            [
                {
                    "name": "WH",
                    "state": "STARTED",
                    "size": "X-Small",
                    "min_cluster_count": "1",
                    "max_cluster_count": "3",
                    "auto_suspend": "60",
                    "auto_resume": "Y",
                    "is_current": "Y",
                }
            ],
        )
        assert len(items) == 1
        assert items[0].name == "WH"
        assert items[0].value == "STARTED"
        assert items[0].category == StatusCategory.PERFORMANCE
        assert items[0].extra["size"] == "X-Small"
        assert items[0].extra["min_cluster_count"] == 1
        assert items[0].extra["max_cluster_count"] == 3
        assert items[0].extra["auto_suspend"] == 60
        assert items[0].extra["auto_resume"] is True
        assert items[0].extra["is_current"] is True

    def test_warehouses_category_filter_returns_nothing_for_configuration(self):
        assert _probe().list_performance_metrics(StatusCategory.CONFIGURATION) == []

    def test_databases_keep_the_show_flags_in_extra(self):
        items = self._run(
            "databases",
            [
                {
                    "name": "ANALYTICS",
                    "owner": "ADMIN",
                    "is_current": "Y",
                    "is_default": "N",
                    "is_transient": "N",
                    "retention_time": "1",
                    "comment": "analytics",
                }
            ],
        )
        assert items[0].name == "ANALYTICS"
        assert items[0].owner == "ADMIN"
        assert items[0].extra["is_current"] is True
        assert items[0].extra["is_default"] is False
        assert items[0].extra["retention_time"] == 1

    def test_users_keep_the_default_role_without_calling_it_an_assigned_role(self):
        items = self._run(
            "users",
            [
                {
                    "name": "ADMIN",
                    "login_name": "ADMIN",
                    "disabled": "N",
                    "default_role": "SYSADMIN",
                    "has_password": "Y",
                }
            ],
        )
        assert items[0].name == "ADMIN"
        assert items[0].roles == []
        assert items[0].is_superuser is False
        assert items[0].extra["default_role"] == "SYSADMIN"
        assert items[0].extra["disabled"] is False
        assert items[0].extra["has_password"] is True


@no_rich
class TestSessionAndStorage:
    def _probe_with_session(self, session_rows, storage_rows=None):
        probe = _probe()
        session_sql, _ = probe._session_sql()
        probe._executor.responses[session_sql] = session_rows
        if storage_rows is not None:
            storage_sql, _ = probe._storage_sql()
            probe._executor.responses[storage_sql] = storage_rows
        return probe

    def test_session_maps_the_context_row(self):
        probe = self._probe_with_session(
            [
                {
                    "SESSION_USER": "ADMIN",
                    "SESSION_ROLE": "SYSADMIN",
                    "SESSION_DATABASE": "ANALYTICS",
                    "SESSION_SCHEMA": "PUBLIC",
                    "SESSION_WAREHOUSE": "WH",
                    "SESSION_VERSION": "9.1.0",
                }
            ]
        )
        session = probe.get_session_info()
        assert session.user == "ADMIN"
        assert session.database == "ANALYTICS"
        assert session.schema == "PUBLIC"
        assert session.extra == {
            "role": "SYSADMIN",
            "warehouse": "WH",
            "version": "9.1.0",
        }

    def test_connection_info_states_the_missing_limit(self):
        info = _probe().get_connection_info()
        assert (info.active_count, info.max_connections, info.idle_count) == (
            None,
            None,
            None,
        )
        assert "does not publish a session-concurrency limit" in info.extra["note"]

    def test_storage_sums_the_active_bytes(self):
        probe = self._probe_with_session(
            [{"SESSION_DATABASE": "ANALYTICS"}],
            [{"ACTIVE_BYTES": "1024", "VISIBLE_ROWS": "2"}],
        )
        storage = probe.get_storage_info()
        assert storage.total_size_bytes == 1024
        assert storage.data_size_bytes is None
        assert storage.extra["database"] == "ANALYTICS"
        assert storage.extra["metric"] == "ACTIVE_BYTES"
        assert storage.extra["visible_rows"] == 2
        assert "reason" not in storage.extra

    def test_storage_without_a_current_database_is_empty_with_a_reason(self):
        probe = self._probe_with_session([{"SESSION_DATABASE": None}])
        storage = probe.get_storage_info()
        assert storage.total_size_bytes is None
        assert "no current database" in storage.extra["reason"]
        # Only the session statement ran; the database-level view was skipped.
        assert len(probe._executor.calls) == 1

    def test_an_unreadable_storage_view_is_empty_with_the_error(self):
        probe = self._probe_with_session(
            [{"SESSION_DATABASE": "ANALYTICS"}],
            RuntimeError("not visible"),
        )
        storage = probe.get_storage_info()
        assert storage.total_size_bytes is None
        assert storage.extra["database"] == "ANALYTICS"
        assert "could not be read" in storage.extra["reason"]
        assert "not visible" in storage.extra["detail"]

    def test_an_empty_view_is_not_reported_as_zero(self):
        probe = self._probe_with_session(
            [{"SESSION_DATABASE": "ANALYTICS"}],
            [{"ACTIVE_BYTES": None, "VISIBLE_ROWS": 0}],
        )
        storage = probe.get_storage_info()
        assert storage.total_size_bytes is None
        assert "ACCOUNTADMIN" in storage.extra["reason"]


@no_rich
class TestOverview:
    def _probe(self):
        probe = _probe()
        executor = probe._executor
        session_sql, _ = probe._session_sql()
        parameters_sql, _ = probe._parameters_sql()
        warehouses_sql, _ = probe._warehouses_sql()
        databases_sql, _ = probe._databases_sql()
        users_sql, _ = probe._users_sql()
        storage_sql, _ = probe._storage_sql()
        executor.responses[session_sql] = [
            {
                "SESSION_USER": "ADMIN",
                "SESSION_DATABASE": "ANALYTICS",
                "SESSION_ROLE": "SYSADMIN",
                "SESSION_WAREHOUSE": "WH",
            }
        ]
        executor.responses[parameters_sql] = [{"key": "TIMEZONE", "value": "UTC"}]
        executor.responses[warehouses_sql] = [{"name": "WH", "state": "STARTED"}]
        executor.responses[databases_sql] = [{"name": "ANALYTICS"}]
        executor.responses[users_sql] = [{"name": "ADMIN"}]
        executor.responses[storage_sql] = [{"ACTIVE_BYTES": 4096, "VISIBLE_ROWS": 1}]
        return probe

    def test_overview_combines_every_family_and_the_backend_version(self):
        status = self._probe().get_overview()
        assert status.server_version == "8.0.0"
        assert status.server_vendor == "Snowflake"
        assert status.server_name == "acct"
        assert status.session.database == "ANALYTICS"
        assert [item.name for item in status.configuration] == ["TIMEZONE"]
        assert [item.name for item in status.performance] == ["WH"]
        assert status.storage.total_size_bytes == 4096
        assert [db.name for db in status.databases] == ["ANALYTICS"]
        assert [user.name for user in status.users] == ["ADMIN"]
        assert "does not publish" in status.connections.extra["note"]

    def test_to_dict_carries_every_family(self):
        payload = self._probe().get_overview().to_dict()
        assert set(payload) >= {
            "server_version",
            "server_vendor",
            "session",
            "configuration",
            "performance",
            "connections",
            "storage",
            "databases",
            "users",
        }
        assert payload["performance"][0]["category"] == "performance"


@no_rich
class TestAsyncIntrospector:
    async def test_the_thread_pool_twin_awaits_every_family(self):
        probe = AsyncSnowflakeStatusIntrospector(_AsyncFakeBackend(), _AsyncFakeExecutor())
        executor = probe._executor
        session_sql, _ = probe._session_sql()
        storage_sql, _ = probe._storage_sql()
        executor.responses[session_sql] = [
            {"SESSION_USER": "ADMIN", "SESSION_DATABASE": "ANALYTICS"}
        ]
        executor.responses[storage_sql] = [{"ACTIVE_BYTES": 2048, "VISIBLE_ROWS": 1}]

        session = await probe.get_session_info()
        assert session.user == "ADMIN"

        storage = await probe.get_storage_info()
        assert storage.total_size_bytes == 2048


@no_rich
class TestStatusProperty:
    def test_sync_status_is_lazily_created_once(self):
        introspector = SnowflakeIntrospector(_FakeBackend(), _FakeExecutor())
        first = introspector.status
        assert isinstance(first, SnowflakeStatusIntrospector)
        assert introspector.status is first

    def test_the_thread_pool_status_is_lazily_created_once(self):
        introspector = AsyncSnowflakeIntrospector(_FakeBackend(), _AsyncFakeExecutor())
        first = introspector.status
        assert isinstance(first, AsyncSnowflakeStatusIntrospector)
        assert introspector.status is first

    def test_the_sync_backend_wires_the_status_introspector(self):
        # The real backend is constructed without connecting: this pins the
        # property and the executor wiring, not a network path.
        from rhosocial.activerecord.backend.impl.snowflake.backend import SnowflakeBackend
        from rhosocial.activerecord.backend.impl.snowflake.config import (
            SnowflakeConnectionConfig,
        )

        backend = SnowflakeBackend(
            connection_config=SnowflakeConnectionConfig(account="acct", database="DB")
        )
        assert isinstance(backend.introspector.status, SnowflakeStatusIntrospector)

    def test_the_thread_pool_backend_wires_the_status_introspector(self):
        from rhosocial.activerecord.backend.impl.snowflake.backend.async_backend import (
            AsyncSnowflakeBackend,
        )
        from rhosocial.activerecord.backend.impl.snowflake.config import (
            SnowflakeConnectionConfig,
        )

        backend = AsyncSnowflakeBackend(
            connection_config=SnowflakeConnectionConfig(account="acct", database="DB")
        )
        assert isinstance(backend.introspector.status, AsyncSnowflakeStatusIntrospector)
