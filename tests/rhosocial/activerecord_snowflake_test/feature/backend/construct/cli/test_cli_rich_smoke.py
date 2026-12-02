# tests/rhosocial/activerecord_snowflake_test/feature/backend/construct/cli/test_cli_rich_smoke.py
"""Style-only smoke tests for the rich rendering path.

``rich`` is optional, and it changes only how a command presents its answer.
What the answer *says* is asserted by the content suite, which marks itself
``no_rich``; this module is the other half of that split. It runs only where
rich is installed, drives the two offline commands that render (``info`` and
``introspect``), and asserts that a frame or an SGR sequence reached the
console -- rendering, not contents. The backend is a stub and the introspector
returns fixed rows, so no account is involved.
"""

import argparse

from rhosocial.activerecord.backend.impl.snowflake.cli import info as info_mod
from rhosocial.activerecord.backend.impl.snowflake.cli import introspect as introspect_mod
from support.rich_env import requires_rich

pytestmark = requires_rich

#: The characters a rich table draws its frame with. Asserting that several of
#: them are present proves a frame reached the console; which frame, and what it
#: holds, is not this module's question.
BOX_CHARS = set("─━│┃┌┏┐┓└┗┘┛├┣┤┫┬┳┴┻┼╋╭╮╰╯┡┩╇╈")


def _boxed(text):
    return {character for character in text if character in BOX_CHARS}


class _StubIntrospector:
    """Fixed rows: all a table needs to draw a body."""

    def list_tables(self, schema=None, include_system=False):
        return [{"name": "ORDERS"}, {"name": "CUSTOMERS"}]


class _StubBackend:
    """The lifecycle the handlers use, with the connection object truthy."""

    def __init__(self, connection_config=None):
        self.connection_config = connection_config
        self._connection = object()
        self.dialect = None  # _require_capability returns early for a stub
        self.introspector = _StubIntrospector()

    def connect(self):
        pass

    def disconnect(self):
        pass


def _make_args(parser_factory, argv):
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command")
    parser_factory(sub)
    return parser.parse_args(argv)


def test_info_renders_styled_lines(capsys):
    """``info`` prints through ``Console(force_terminal=True)``; the SGR proves it ran."""
    info_mod.handle(_make_args(info_mod.create_parser, ["info", "-o", "table"]))
    out = capsys.readouterr().out
    assert "\x1b[" in out  # styled output, i.e. rich ran
    assert not out.lstrip().startswith("{")  # not the no-rich JSON fallback


def test_introspect_renders_a_table(capsys, monkeypatch):
    """``introspect`` lays its listing out through the table provider."""
    monkeypatch.setattr(introspect_mod, "SnowflakeBackend", _StubBackend)
    monkeypatch.setattr(introspect_mod, "resolve_connection_config_from_args", lambda args: "CFG")
    introspect_mod.handle(
        _make_args(
            introspect_mod.create_parser,
            ["introspect", "tables", "--account", "acct", "-o", "table"],
        )
    )
    out = capsys.readouterr().out
    boxed = _boxed(out)
    assert len(boxed) >= 4, f"no rich frame in the introspect output: {boxed}"
    assert not out.lstrip().startswith("{")  # not the no-rich JSON fallback
