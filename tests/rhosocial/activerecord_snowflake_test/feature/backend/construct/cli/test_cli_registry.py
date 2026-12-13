# tests/rhosocial/activerecord_snowflake_test/feature/backend/construct/cli/test_cli_registry.py
"""The subcommand registry: one list, and a parser that agrees with it.

A command that appears in ``COMMAND_NAMES`` but is never registered is a
"ghost": ``--help`` does not show it and invoking it reports ``invalid choice``.
These tests pin the advertised list, the registered choices, and the handler
lookup to the same ten names, so the three cannot drift apart again.
"""

import argparse

from rhosocial.activerecord.backend.impl.snowflake.cli import (
    COMMAND_NAMES,
    get_handler,
    register_commands,
)

EXPECTED_COMMANDS = [
    "info",
    "query",
    "explain",
    "introspect",
    "status",
    "named-expression",
    "named-procedure",
    "named-procedure-graph",
    "named-migration",
    "named-connection",
]


def build_top_parser():
    top = argparse.ArgumentParser()
    subparsers = top.add_subparsers(dest="command")
    register_commands(subparsers)
    return top, subparsers


class TestCommandRegistry:
    def test_the_advertised_list_is_the_ten_commands(self):
        assert COMMAND_NAMES == EXPECTED_COMMANDS

    def test_every_advertised_command_is_registered(self):
        _top, subparsers = build_top_parser()
        assert set(subparsers.choices) == set(COMMAND_NAMES)

    def test_every_advertised_command_has_a_handler(self):
        for name in COMMAND_NAMES:
            assert callable(get_handler(name))

    def test_an_unknown_command_is_not_registered(self):
        _top, subparsers = build_top_parser()
        assert "statuses" not in subparsers.choices

    def test_parser_choices_are_the_ten_commands(self):
        _top, subparsers = build_top_parser()
        assert sorted(subparsers.choices) == sorted(EXPECTED_COMMANDS)
