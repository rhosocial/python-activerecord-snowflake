# tests/rhosocial/activerecord_snowflake_test/feature/backend/construct/cli/test_named_connection_cli.py
"""Offline tests for the ``named-connection`` adapter.

A throwaway module is written into a temporary directory and put on
``sys.path``, so discovery, description and resolution run against a real
callable without touching a database or a driver.
"""

import argparse
import importlib
import uuid
from unittest.mock import MagicMock

import pytest

from rhosocial.activerecord.backend.impl.snowflake.cli import named_connection as mod
from rhosocial.activerecord.backend.impl.snowflake.cli import output as cli_output
from rhosocial.activerecord.backend.impl.snowflake.cli.connection import (
    resolve_connection_config_from_args,
)
from rhosocial.activerecord.backend.impl.snowflake.config import SnowflakeConnectionConfig

MODULE_SOURCE = '''
from rhosocial.activerecord.backend.impl.snowflake.config import SnowflakeConnectionConfig


def prod_db(warehouse="WH"):
    """Production account."""
    return SnowflakeConnectionConfig(
        account="acct",
        database="ANALYTICS",
        warehouse=warehouse,
        username="admin",
        password="secret",
    )
'''


def build_parser():
    top = argparse.ArgumentParser()
    subparsers = top.add_subparsers(dest="command")
    mod.create_parser(subparsers)
    return top


def parse(*argv):
    return build_parser().parse_args(["named-connection", *argv])


@pytest.fixture
def fixture_module(tmp_path, monkeypatch):
    name = f"snowflake_cli_connections_{uuid.uuid4().hex}"
    (tmp_path / f"{name}.py").write_text(MODULE_SOURCE, encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    importlib.invalidate_caches()
    yield name
    import sys

    sys.modules.pop(name, None)


class RecordingProvider:
    def __init__(self):
        self.tables = []

    def print_table(self, rows, title=None, columns=None):
        self.tables.append((rows, title, columns))


class TestListAndShow:
    def test_list_reports_the_connections_in_the_module(self, fixture_module, monkeypatch):
        provider = RecordingProvider()
        monkeypatch.setattr(cli_output, "create_provider", lambda *a, **k: provider)

        mod.handle(parse("--list", fixture_module))

        assert len(provider.tables) == 1
        rows, title, columns = provider.tables[0]
        assert title == f"Module: {fixture_module}"
        assert [row["Name"] for row in rows] == ["prod_db"]
        assert columns == ["Name", "Parameters", "Brief"]

    def test_show_prints_the_signature_and_masks_the_password(self, fixture_module, capsys):
        mod.handle(parse("--show", f"{fixture_module}.prod_db"))

        out = capsys.readouterr().out
        assert "Connection:" in out
        assert f"{fixture_module}.prod_db" in out
        assert "Parameters:" in out
        assert "secret" not in out

    def test_describe_resolves_the_configuration(self, fixture_module, capsys):
        mod.handle(
            parse(
                "--describe",
                f"{fixture_module}.prod_db",
                "--param",
                "warehouse=ANALYTICS_WH",
            )
        )

        out = capsys.readouterr().out
        assert "Resolved Configuration:" in out
        assert "ANALYTICS_WH" in out
        assert "****" in out  # the password field is masked


class TestHandleWithoutAMode:
    def test_no_mode_prints_help_and_returns(self, capsys):
        provider = MagicMock()
        mod.handle(parse())

        out = capsys.readouterr().out
        assert "named-connection" in out
        provider.print_table.assert_not_called()


class TestConnectionResolution:
    def _args(self, **overrides):
        values = dict(
            named_connection=None,
            connection_params=[],
            account="acct",
            host=None,
            port=443,
            database="ANALYTICS",
            schema="PUBLIC",
            warehouse="WH",
            role="ANALYST",
            user="admin",
            password="secret",
            authenticator=None,
        )
        values.update(overrides)
        return argparse.Namespace(**values)

    def test_explicit_parameters_are_the_fallback(self):
        config = resolve_connection_config_from_args(self._args())

        assert isinstance(config, SnowflakeConnectionConfig)
        assert config.account == "acct"
        assert config.database == "ANALYTICS"
        assert config.username == "admin"
        assert config.warehouse == "WH"

    def test_named_connection_with_params_wins_over_explicit_parameters(self, monkeypatch):
        resolver = MagicMock()
        resolver.load.return_value = resolver
        resolver.resolve.return_value = "NAMED_CFG"
        monkeypatch.setattr(
            "rhosocial.activerecord.backend.named_connection.NamedConnectionResolver",
            lambda name: resolver,
        )

        config = resolve_connection_config_from_args(
            self._args(
                named_connection="myapp.connections.prod_db",
                connection_params=["warehouse=NAMED_WH"],
            )
        )

        assert config == "NAMED_CFG"
        resolver.load.assert_called_once()
        resolver.resolve.assert_called_once_with({"warehouse": "NAMED_WH"})

    def test_named_connection_without_params_resolves_defaults(self, monkeypatch):
        resolver = MagicMock()
        resolver.load.return_value = resolver
        resolver.resolve.return_value = "NAMED_CFG"
        monkeypatch.setattr(
            "rhosocial.activerecord.backend.named_connection.NamedConnectionResolver",
            lambda name: resolver,
        )

        resolve_connection_config_from_args(
            self._args(named_connection="myapp.connections.prod_db")
        )

        resolver.resolve.assert_called_once_with({})
