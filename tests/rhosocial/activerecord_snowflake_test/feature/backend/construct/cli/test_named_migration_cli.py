# tests/rhosocial/activerecord_snowflake_test/feature/backend/construct/cli/test_named_migration_cli.py
"""Offline tests for the ``named-migration`` adapter.

The shared handler is replaced with a recorder, so these tests pin the parser
contract and the two factories the adapter hands over: the synchronous one is
already connected, the asynchronous one is not (the shared async handler calls
``await backend.connect()`` itself). No driver is imported.
"""

import argparse
from unittest.mock import MagicMock

from rhosocial.activerecord.backend.migration import cli as core_cli

from rhosocial.activerecord.backend.impl.snowflake.cli import named_migration as mod


def build_parser():
    top = argparse.ArgumentParser()
    subparsers = top.add_subparsers(dest="command")
    mod.create_parser(subparsers)
    return top


def parse(*argv):
    return build_parser().parse_args(["named-migration", *argv])


def patch_handler(monkeypatch):
    captured = {}

    def fake_handle(*args, **kwargs):
        captured["args"] = args
        captured["kwargs"] = kwargs

    monkeypatch.setattr(core_cli, "handle_named_migration", fake_handle)
    monkeypatch.setattr(mod, "create_provider", lambda *a, **k: MagicMock())
    monkeypatch.setattr(mod, "resolve_connection_config_from_args", lambda args: "CFG")
    return captured


class FakeAsyncBackend:
    instances = []

    def __init__(self, connection_config=None):
        self.connection_config = connection_config
        self._connection = None
        self.connect_calls = 0
        FakeAsyncBackend.instances.append(self)

    async def connect(self):
        self.connect_calls += 1
        self._connection = object()

    async def disconnect(self):
        self._connection = None


class FakeSyncBackend:
    instances = []

    def __init__(self, connection_config=None):
        self.connection_config = connection_config
        self._connection = None
        self.connected = False
        self.introspected = False
        FakeSyncBackend.instances.append(self)

    def connect(self):
        self.connected = True
        self._connection = object()

    def introspect_and_adapt(self):
        self.introspected = True

    def disconnect(self):
        self._connection = None


class TestCreateParser:
    def test_defaults(self):
        args = parse("myapp.migrations.v001.CreateUsersTable")
        assert args.qualified_name == "myapp.migrations.v001.CreateUsersTable"
        assert args.direction == "up"
        assert args.is_async is False
        assert args.named_connection is None
        assert args.connection_params == []

    def test_both_spellings_set_the_same_flag(self):
        assert parse("myapp.migrations", "--async").is_async is True
        assert parse("myapp.migrations", "--use-async").is_async is True

    def test_named_connection_and_conn_param_are_shared_arguments(self):
        args = parse(
            "myapp.migrations",
            "--named-connection",
            "myapp.connections.prod_db",
            "--conn-param",
            "warehouse=WH",
            "--conn-param",
            "role=ANALYST",
        )
        assert args.named_connection == "myapp.connections.prod_db"
        assert args.connection_params == ["warehouse=WH", "role=ANALYST"]


class TestHandleDispatch:
    def test_sync_factory_connects_and_introspects(self, monkeypatch):
        captured = patch_handler(monkeypatch)
        monkeypatch.setattr(mod, "SnowflakeBackend", FakeSyncBackend)

        mod.handle(parse("myapp.migrations.v001.CreateUsersTable"))

        kwargs = captured["kwargs"]
        assert "backend_async_factory" not in kwargs
        backend = kwargs["backend_factory"]()

        assert backend.connection_config == "CFG"
        assert backend.connected is True
        assert backend.introspected is True

    def test_second_factory_returns_an_unconnected_backend(self, monkeypatch):
        captured = patch_handler(monkeypatch)
        FakeAsyncBackend.instances = []
        monkeypatch.setattr(mod, "AsyncSnowflakeBackend", FakeAsyncBackend)

        mod.handle(parse("myapp.migrations.v001.CreateUsersTable", "--async"))

        kwargs = captured["kwargs"]
        assert "backend_async_factory" in kwargs
        assert "disconnect_async" in kwargs

        backend = kwargs["backend_async_factory"]()

        assert backend.connection_config == "CFG"
        assert backend._connection is None
        assert backend.connect_calls == 0

    def test_disconnect_helper_accepts_the_core_supplied_target(self, monkeypatch):
        import asyncio

        captured = patch_handler(monkeypatch)
        FakeAsyncBackend.instances = []
        monkeypatch.setattr(mod, "AsyncSnowflakeBackend", FakeAsyncBackend)

        mod.handle(parse("myapp.migrations.v001.CreateUsersTable", "--async"))

        backend = captured["kwargs"]["backend_async_factory"]()
        backend._connection = object()
        asyncio.run(captured["kwargs"]["disconnect_async"](backend))

        assert backend._connection is None
