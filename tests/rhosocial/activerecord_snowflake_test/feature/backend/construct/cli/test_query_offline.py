# tests/rhosocial/activerecord_snowflake_test/feature/backend/construct/cli/test_query_offline.py
"""Offline unit tests for ``impl.snowflake.cli.query``.

No driver is imported and no connection is opened: the backend, the provider,
the logging configuration and the streams are all stubbed. These tests pin the
parser, the SQL-source selection, the one-statement rule, and that ``handle()``
dispatches to the sync or async execution path according to ``--async``.
"""

import argparse
from unittest.mock import AsyncMock, MagicMock

import pytest
from rhosocial.activerecord.backend.errors import ConnectionError, QueryError

from rhosocial.activerecord.backend.impl.snowflake.cli import query as mod
from rhosocial.activerecord.backend.impl.snowflake.cli.output import OUTPUT_CHOICES


def build_parser():
    top = argparse.ArgumentParser()
    subparsers = top.add_subparsers(dest="command")
    mod.create_parser(subparsers)
    return top


def parse(*argv):
    return build_parser().parse_args(["query", *argv])


def make_args(**overrides):
    values = dict(
        sql=None,
        file=None,
        output="json",
        log_level="INFO",
        rich_ascii=False,
        is_async=False,
        named_connection=None,
        connection_params=[],
    )
    values.update(overrides)
    return argparse.Namespace(**values)


def make_result(data=None, affected_rows=2, duration=0.25):
    result = MagicMock()
    result.affected_rows = affected_rows
    result.duration = duration
    result.data = data
    return result


def patch_handle_env(monkeypatch, is_async=False):
    """Patch every seam ``handle()`` reaches before it builds a backend."""
    provider = MagicMock()
    monkeypatch.setattr(mod, "create_provider", lambda fmt, ascii_borders=False: provider)
    monkeypatch.setattr(mod, "RICH_AVAILABLE", False)
    monkeypatch.setattr(mod.logging, "basicConfig", lambda **kwargs: None)
    monkeypatch.setattr(mod, "resolve_connection_config_from_args", lambda args: "CFG")

    if is_async:
        backend_cls = MagicMock(name="AsyncSnowflakeBackend")
        execute = AsyncMock(name="_execute_query_async")
        monkeypatch.setattr(mod, "AsyncSnowflakeBackend", backend_cls)
        monkeypatch.setattr(mod, "_execute_query_async", execute)
    else:
        backend_cls = MagicMock(name="SnowflakeBackend")
        execute = MagicMock(name="_execute_query_sync")
        monkeypatch.setattr(mod, "SnowflakeBackend", backend_cls)
        monkeypatch.setattr(mod, "_execute_query_sync", execute)

    return provider, backend_cls, execute


class TestCreateParser:
    def test_defaults(self):
        args = parse()
        assert args.sql is None
        assert args.file is None
        assert args.output == "table"
        assert args.log_level == "INFO"
        assert args.rich_ascii is False
        assert args.is_async is False

    def test_sql_is_an_optional_positional(self):
        assert parse("SELECT 1").sql == "SELECT 1"

    def test_file_flags(self):
        assert parse("-f", "query.sql").file == "query.sql"
        assert parse("--file", "query.sql").file == "query.sql"

    @pytest.mark.parametrize("choice", OUTPUT_CHOICES)
    def test_output_choices(self, choice):
        assert parse("-o", choice).output == choice

    def test_an_unknown_output_exits_two(self):
        with pytest.raises(SystemExit) as exc:
            parse("-o", "yaml")
        assert exc.value.code == 2

    def test_both_spellings_set_the_same_flag(self):
        assert parse("--async", "SELECT 1").is_async is True
        assert parse("--use-async", "SELECT 1").is_async is True

    def test_log_level_and_rich_ascii(self):
        args = parse("--log-level", "DEBUG", "--rich-ascii", "SELECT 1")
        assert args.log_level == "DEBUG"
        assert args.rich_ascii is True


class TestHandleValidation:
    def test_an_invalid_log_level_raises(self):
        with pytest.raises(ValueError, match="Invalid log level"):
            mod.handle(make_args(sql="SELECT 1", log_level="NOPE"))

    def test_no_sql_anywhere_exits_one(self, monkeypatch, capsys):
        provider = MagicMock()
        monkeypatch.setattr(mod, "create_provider", lambda *a, **k: provider)
        monkeypatch.setattr(mod, "RICH_AVAILABLE", False)
        monkeypatch.setattr(mod.logging, "basicConfig", lambda **kwargs: None)
        monkeypatch.setattr(mod.sys, "stdin", MagicMock(isatty=lambda: True))

        with pytest.raises(SystemExit) as exc:
            mod.handle(make_args())

        assert exc.value.code == 1
        assert "No SQL query provided" in capsys.readouterr().err
        provider.display_greeting.assert_called_once()

    def test_multiple_statements_are_refused(self, monkeypatch, capsys):
        _provider, _backend_cls, execute = patch_handle_env(monkeypatch)

        with pytest.raises(SystemExit) as exc:
            mod.handle(make_args(sql="SELECT 1; SELECT 2"))

        assert exc.value.code == 1
        execute.assert_not_called()

    def test_a_single_trailing_semicolon_is_allowed(self, monkeypatch):
        _provider, backend_cls, execute = patch_handle_env(monkeypatch)

        mod.handle(make_args(sql="SELECT 1;"))

        assert execute.call_args.args[0] == "SELECT 1;"
        assert execute.call_args.args[1] is backend_cls.return_value


class TestHandleDispatch:
    def test_sync_path_builds_the_sync_backend(self, monkeypatch):
        provider, backend_cls, execute = patch_handle_env(monkeypatch)

        mod.handle(make_args(sql="SELECT 1", rich_ascii=True))

        backend_cls.assert_called_once_with(connection_config="CFG")
        assert execute.call_args.args == (
            "SELECT 1",
            backend_cls.return_value,
            provider,
        )
        assert execute.call_args.kwargs == {"use_ascii": True}

    def test_second_path_builds_the_backend(self, monkeypatch):
        provider, backend_cls, execute = patch_handle_env(monkeypatch, is_async=True)

        mod.handle(make_args(sql="SELECT 1", is_async=True))

        backend_cls.assert_called_once_with(connection_config="CFG")
        execute.assert_awaited_once()
        assert execute.await_args.args == (
            "SELECT 1",
            backend_cls.return_value,
            provider,
        )

    def test_file_content_is_used_when_sql_is_absent(self, monkeypatch, tmp_path):
        _provider, _backend_cls, execute = patch_handle_env(monkeypatch)
        sql_file = tmp_path / "query.sql"
        sql_file.write_text("SELECT 2", encoding="utf-8")

        mod.handle(make_args(file=str(sql_file)))

        assert execute.call_args.args[0] == "SELECT 2"

    def test_a_missing_file_exits_one(self, monkeypatch):
        patch_handle_env(monkeypatch)

        with pytest.raises(SystemExit) as exc:
            mod.handle(make_args(file="missing.sql"))

        assert exc.value.code == 1

    def test_stdin_is_used_when_not_a_tty(self, monkeypatch):
        _provider, _backend_cls, execute = patch_handle_env(monkeypatch)
        stdin = MagicMock()
        stdin.isatty.return_value = False
        stdin.read.return_value = "SELECT 3"
        monkeypatch.setattr(mod.sys, "stdin", stdin)

        mod.handle(make_args())

        assert execute.call_args.args[0] == "SELECT 3"


class TestExecuteQuerySync:
    def test_success_with_data_reports_and_disconnects(self):
        backend = MagicMock()
        backend._connection = object()
        backend.execute.return_value = make_result(data=[{"id": 1}])
        provider = MagicMock()

        mod._execute_query_sync("SELECT 1", backend, provider, use_ascii=True)

        backend.connect.assert_called_once()
        provider.display_query.assert_called_once_with("SELECT 1", is_async=False)
        provider.display_success.assert_called_once_with(2, 0.25)
        provider.display_results.assert_called_once_with([{"id": 1}], use_ascii=True)
        provider.display_disconnect.assert_called_once_with(is_async=False)

    def test_an_empty_result_is_reported_as_no_data(self):
        backend = MagicMock()
        backend._connection = object()
        backend.execute.return_value = make_result(data=[])
        provider = MagicMock()

        mod._execute_query_sync("SELECT 1", backend, provider)

        provider.display_success.assert_called_once()
        provider.display_no_data.assert_called_once()
        provider.display_results.assert_not_called()

    @pytest.mark.parametrize(
        "error,method",
        [
            (ConnectionError("nope"), "display_connection_error"),
            (QueryError("bad"), "display_query_error"),
            (RuntimeError("boom"), "display_unexpected_error"),
        ],
    )
    def test_errors_exit_one(self, error, method):
        backend = MagicMock()
        backend._connection = None
        backend.connect.side_effect = error
        provider = MagicMock()

        with pytest.raises(SystemExit) as exc:
            mod._execute_query_sync("SELECT 1", backend, provider)

        assert exc.value.code == 1
        getattr(provider, method).assert_called_once()


class TestExecuteQueryAsync:
    def _backend(self, result):
        backend = MagicMock()
        backend._connection = object()
        backend.connect = AsyncMock()
        backend.execute = AsyncMock(return_value=result)
        backend.disconnect = AsyncMock()
        return backend

    async def test_success_with_data_reports_and_disconnects(self):
        backend = self._backend(make_result(data=[{"id": 1}]))
        provider = MagicMock()

        await mod._execute_query_async("SELECT 1", backend, provider, use_ascii=True)

        backend.execute.assert_awaited_once_with("SELECT 1")
        provider.display_query.assert_called_once_with("SELECT 1", is_async=True)
        provider.display_results.assert_called_once_with([{"id": 1}], use_ascii=True)
        provider.display_disconnect.assert_called_once_with(is_async=True)
        backend.disconnect.assert_awaited_once()

    async def test_an_error_exits_one_and_still_disconnects(self):
        backend = self._backend(None)
        backend.execute.side_effect = QueryError("bad")
        provider = MagicMock()

        with pytest.raises(SystemExit) as exc:
            await mod._execute_query_async("SELECT 1", backend, provider)

        assert exc.value.code == 1
        provider.display_query_error.assert_called_once()
        backend.disconnect.assert_awaited_once()
