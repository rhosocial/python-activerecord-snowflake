# tests/rhosocial/activerecord_snowflake_test/feature/backend/construct/cli/test_cli_explain.py
"""Offline tests for Snowflake's ``explain`` CLI adapter.

The shared ``rhosocial.activerecord.backend.cli.explain`` owns the command.
These tests pin the Snowflake half: the parser surface and connection flags,
the sync/async backend factories, and that ``handle()`` drives the shared
command through the generated EXPLAIN SQL. No connector is imported and no
account is contacted; the backend classes are replaced with recorder doubles
and the real dialect renders the SQL.
"""

from __future__ import annotations

import argparse
import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from rhosocial.activerecord.backend.cli import explain as explain_cli
from rhosocial.activerecord.backend.impl.snowflake.cli import explain as mod
from rhosocial.activerecord.backend.impl.snowflake.dialect import SnowflakeDialect
from rhosocial.activerecord.backend.schema import StatementType


def build_parser():
    top = argparse.ArgumentParser(prog="snowflake")
    subparsers = top.add_subparsers(dest="command")
    mod.create_parser(subparsers)
    return top


def parse(*argv):
    return build_parser().parse_args(["explain", *argv])


class _SyncBackend:
    """Records the SQL the shared command asks it to execute."""

    def __init__(self):
        self.dialect = SnowflakeDialect(version=(8, 0, 0))
        self.executed = []
        self._connection = None

    def connect(self):
        self._connection = object()

    def introspect_and_adapt(self):
        pass

    def disconnect(self):
        self._connection = None

    def execute(self, sql, params, options=None):
        self.executed.append((sql, params, options))
        return SimpleNamespace(data=[{"PLAN": "table_scan"}], duration=0.01)


class _AsyncBackend:
    """Async twin of :class:`_SyncBackend`."""

    def __init__(self):
        self.dialect = SnowflakeDialect(version=(8, 0, 0))
        self.executed = []
        self._connection = None

    async def connect(self):
        self._connection = object()

    async def introspect_and_adapt(self):
        pass

    async def disconnect(self):
        self._connection = None

    async def execute(self, sql, params, options=None):
        self.executed.append((sql, params, options))
        return SimpleNamespace(data=[{"PLAN": "async"}], duration=0.01)


class TestExplainParser:
    def test_defaults(self):
        args = parse()
        assert args.output == "table"
        assert args.sql is None
        assert args.file is None
        assert args.named_query is None
        assert args.analyze is False
        assert args.verbose is False
        assert args.costs == "on"
        assert args.plan_format is None
        assert args.dry_run is False
        assert args.force is False
        assert args.params == []
        assert args.log_level == "INFO"
        assert args.rich_ascii is False
        assert args.is_async is False
        assert args.account is None
        assert args.host is None
        assert args.port == 443
        assert args.database is None
        assert args.schema == "PUBLIC"
        assert args.warehouse is None
        assert args.role is None
        assert args.user is None
        assert args.password is None
        assert args.authenticator is None

    def test_sql_is_an_optional_positional(self):
        assert parse("SELECT 1").sql == "SELECT 1"

    def test_explain_flags(self):
        args = parse(
            "--analyze",
            "--verbose",
            "--costs",
            "off",
            "--buffers",
            "--timing",
            "--settings",
            "--wal",
            "--plan-format",
            "json",
            "--dry-run",
            "--force",
            "--param",
            "id=7",
            "--named-query",
            "myapp.queries.select",
            "--log-level",
            "DEBUG",
            "--rich-ascii",
        )
        assert args.analyze is True
        assert args.verbose is True
        assert args.costs == "off"
        assert args.buffers is True
        assert args.timing is True
        assert args.settings is True
        assert args.wal is True
        assert args.plan_format == "json"
        assert args.dry_run is True
        assert args.force is True
        assert args.params == ["id=7"]
        assert args.named_query == "myapp.queries.select"
        assert args.log_level == "DEBUG"
        assert args.rich_ascii is True

    def test_output_and_file_flags(self):
        assert parse("-o", "json", "-f", "q.sql").output == "json"
        assert parse("-f", "q.sql").file == "q.sql"

    def test_snowflake_connection_flags(self):
        args = parse(
            "--account",
            "acct",
            "--host",
            "db.example",
            "--port",
            "8443",
            "--database",
            "ANALYTICS",
            "--schema",
            "REPORTING",
            "--warehouse",
            "WH",
            "--role",
            "ANALYST",
            "--user",
            "app",
            "--password",
            "secret",
            "--authenticator",
            "externalbrowser",
            "--use-async",
        )
        assert args.account == "acct"
        assert args.host == "db.example"
        assert args.port == 8443
        assert args.database == "ANALYTICS"
        assert args.schema == "REPORTING"
        assert args.warehouse == "WH"
        assert args.role == "ANALYST"
        assert args.user == "app"
        assert args.password == "secret"
        assert args.authenticator == "externalbrowser"
        assert args.is_async is True

    def test_unknown_output_is_rejected(self):
        with pytest.raises(SystemExit) as exc:
            parse("-o", "yaml")
        assert exc.value.code == 2


class TestExplainAdapter:
    def test_sync_factory_uses_the_resolved_connection(self, monkeypatch):
        backend_cls = MagicMock()
        monkeypatch.setattr(mod, "SnowflakeBackend", backend_cls)
        monkeypatch.setattr(mod, "resolve_connection_config_from_args", lambda args: "CFG")
        assert mod._ADAPTER.open_sync_backend(parse()) is backend_cls.return_value
        backend_cls.assert_called_once_with(connection_config="CFG")

    def test_background_factory_uses_the_resolved_connection(self, monkeypatch):
        backend_cls = MagicMock()
        monkeypatch.setattr(mod, "AsyncSnowflakeBackend", backend_cls)
        monkeypatch.setattr(mod, "resolve_connection_config_from_args", lambda args: "CFG")
        assert mod._ADAPTER.open_async_backend(parse()) is backend_cls.return_value
        backend_cls.assert_called_once_with(connection_config="CFG")

    def test_default_event_loop_is_used(self):
        """Snowflake's async backend wraps sync I/O in an executor."""
        assert not hasattr(mod._ADAPTER, "run_coroutine")


class TestExplainHandleDispatch:
    def _patch_sync_backend(self, monkeypatch, backend):
        monkeypatch.setattr(mod, "SnowflakeBackend", lambda **kwargs: backend)
        monkeypatch.setattr(mod, "resolve_connection_config_from_args", lambda args: "CFG")

    def _patch_async_backend(self, monkeypatch, backend):
        monkeypatch.setattr(mod, "AsyncSnowflakeBackend", lambda **kwargs: backend)
        monkeypatch.setattr(mod, "resolve_connection_config_from_args", lambda args: "CFG")

    def test_sync_handle_executes_the_generated_explain(self, monkeypatch, capsys):
        backend = _SyncBackend()
        self._patch_sync_backend(monkeypatch, backend)

        mod.handle(parse("-o", "json", "SELECT * FROM users"))

        assert backend.executed[0][0] == "EXPLAIN SELECT * FROM users"
        assert backend.executed[0][2].stmt_type is StatementType.EXPLAIN
        assert json.loads(capsys.readouterr().out) == [{"PLAN": "table_scan"}]

    def test_handle_executes_generated_explain_for_parallel_path(self, monkeypatch, capsys):
        backend = _AsyncBackend()
        self._patch_async_backend(monkeypatch, backend)

        mod.handle(parse("--async", "-o", "json", "SELECT * FROM users"))

        assert backend.executed[0][0] == "EXPLAIN SELECT * FROM users"
        assert backend.executed[0][2].stmt_type is StatementType.EXPLAIN
        assert json.loads(capsys.readouterr().out) == [{"PLAN": "async"}]

    def test_dry_run_prints_sql_and_executes_nothing(self, monkeypatch, capsys):
        backend = _SyncBackend()
        self._patch_sync_backend(monkeypatch, backend)

        code = explain_cli.run(parse("--dry-run", "SELECT * FROM users"), mod._ADAPTER)

        assert code == explain_cli.EXIT_ACTION
        output = capsys.readouterr().out
        assert "EXPLAIN SELECT * FROM users" in output
        assert "Params: ()" in output
        assert backend.executed == []

    def test_json_format_uses_the_using_spelling(self, monkeypatch, capsys):
        backend = _SyncBackend()
        self._patch_sync_backend(monkeypatch, backend)

        mod.handle(parse("--plan-format", "json", "-o", "json", "SELECT * FROM users"))

        assert backend.executed[0][0] == "EXPLAIN USING JSON SELECT * FROM users"

    def test_unsupported_format_is_refused_by_the_dialect(self, monkeypatch, capsys):
        backend = _SyncBackend()
        self._patch_sync_backend(monkeypatch, backend)

        code = explain_cli.run(parse("--plan-format", "xml", "SELECT * FROM users"), mod._ADAPTER)

        assert code == explain_cli.EXIT_REFUSED
        assert "EXPLAIN FORMAT XML" in capsys.readouterr().err
        assert backend.executed == []

    def test_handle_translates_a_non_zero_exit_to_system_exit(self, monkeypatch):
        with monkeypatch.context() as patch_context:
            patch_context.setattr(mod.explain_cli, "run", lambda args, adapter, out=None: 4)
            with pytest.raises(SystemExit) as exc:
                mod.handle(parse())
        assert exc.value.code == 4
