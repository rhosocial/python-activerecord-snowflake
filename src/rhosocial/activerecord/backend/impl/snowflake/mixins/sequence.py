# src/rhosocial/activerecord/backend/impl/snowflake/mixins/sequence.py
"""Snowflake's own ``CREATE`` / ``ALTER`` / ``DROP SEQUENCE`` formatters.

Snowflake has real sequence objects, but its sequence grammar is not the
SQL-standard shape core's
:class:`~rhosocial.activerecord.backend.dialect.mixins.SequenceMixin` formats.
Three differences force this dialect to state its own formatters:

* Snowflake accepts ``START``, ``INCREMENT``, ``ORDER`` / ``NOORDER``,
  ``IF NOT EXISTS``, ``OR REPLACE`` and ``COMMENT`` on ``CREATE SEQUENCE``,
  and nothing else. It rejects ``MINVALUE``, ``MAXVALUE``, ``CYCLE``,
  ``CACHE`` and ``OWNED BY`` outright -- its own ``SEQUENCES`` metadata view
  reports ``MINIMUM_VALUE``, ``MAXIMUM_VALUE`` and ``CYCLE_OPTION`` as "Not
  applicable for Snowflake". Core's mixin emits all five of those shapes, so
  inheriting it would hand Snowflake SQL the server refuses to parse.
* ``ALTER SEQUENCE`` cannot change the initial value. The reference's usage
  notes say the first value cannot be changed after the sequence is created,
  and the command has neither a ``START`` nor a ``RESTART`` clause. An
  ``AlterSequenceStatement`` asking for either is refused rather than
  formatted.
* The order spelling is ``NOORDER``, one word, where core's shared formatter
  writes ``NO ORDER``.

``COMMENT`` is a Snowflake-only option that core's ``CreateSequenceStatement``
has no field for. It is recorded here rather than carried: adding a field to a
core expression is core's decision, not this backend's. When core grows one,
the clause belongs after ``ORDER`` / ``NOORDER``, as the reference grammar
shows.

Retrieving a value is ``seq.nextval`` -- a property on the sequence, not the
``nextval('seq')`` function form -- and is not a DDL concern; this mixin carries
only the three statements.

The capability probes live in
:class:`~rhosocial.activerecord.backend.impl.snowflake.mixins.capabilities.SnowflakeCapabilityMixin`,
which precedes the core ``SequenceMixin`` in the dialect's base list; the
formatters here are placed immediately before ``SequenceMixin`` so they win the
same way.
"""
from typing import Tuple, TYPE_CHECKING

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError

if TYPE_CHECKING:  # pragma: no cover
    from rhosocial.activerecord.backend.expression.statements import (
        AlterSequenceStatement,
        CreateSequenceStatement,
        DropSequenceStatement,
    )
    from ..expression.statements.sequence import SnowflakeNextvalExpression


class SnowflakeSequenceMixin:
    """Snowflake's own ``CREATE`` / ``ALTER`` / ``DROP SEQUENCE`` formatters."""
    # Container: a statement / type aggregation, not one capability question.
    __capability_kind__ = "container"

    def format_create_sequence_statement(
        self, expr: "CreateSequenceStatement"
    ) -> Tuple[str, tuple]:
        """Format ``CREATE SEQUENCE`` in Snowflake's grammar.

        Syntax (Snowflake SQL reference)::

            CREATE [ OR REPLACE ] SEQUENCE [ IF NOT EXISTS ] <name>
              [ WITH ]
              [ START [ WITH ] [ = ] <initial_value> ]
              [ INCREMENT [ BY ] [ = ] <sequence_interval> ]
              [ { ORDER | NOORDER } ]
              [ COMMENT = '<string_literal>' ]

        ``OR REPLACE`` and ``COMMENT`` have no field on core's
        ``CreateSequenceStatement`` and so are never emitted here; the class
        docstring above says where ``COMMENT`` belongs when core grows one.

        Every option is answered by its own capability probe: ``start`` by
        :meth:`supports_sequence_start`, ``increment`` by
        :meth:`supports_sequence_increment`, ``order`` by
        :meth:`supports_sequence_order`, and ``minvalue``, ``maxvalue``,
        ``cycle``, ``cache`` and ``owned_by`` by the probes named after them.
        The decision therefore lives with the capability declaration rather
        than being hard-coded here: an option is emitted only where its probe
        accepts it, and refused by name where it does not.

        The two-spelling options each carry one parameter per spelling
        (``cycle`` / ``no_cycle``, ``cache`` / ``no_cache``, ``order`` /
        ``no_order``). The parameter selects the spelling; the probe answers
        whether the dialect can express the option at all. An unset pair
        formats nothing, and an explicit spelling whose probe answers ``False``
        raises -- ``no_cycle=True`` and ``no_cache=True`` are refused by name
        exactly like their positive counterparts, never dropped.

        Raises:
            TypeError: ``expr.sequence`` is not a
                :class:`~rhosocial.activerecord.backend.expression.objects.Sequence`.
                A table would format its own name, producing a well-formed
                ``CREATE SEQUENCE`` over that table's name.
            UnsupportedFeatureError: an option the dialect cannot express was
                requested -- any of ``start``, ``increment``, ``minvalue``,
                ``maxvalue``, ``cycle``/``no_cycle``, ``cache``/``no_cache``,
                ``order``/``no_order`` or ``owned_by`` whose probe answers
                ``False``. The clause is refused rather than dropped, because
                dropping it would change the statement's meaning.
        """
        from rhosocial.activerecord.backend.expression.objects import Sequence

        if not isinstance(expr.sequence, Sequence):
            raise TypeError(
                f"{type(expr).__name__}.sequence must be a Sequence, "
                f"got {type(expr.sequence).__name__}"
            )

        # A malformed two-spelling option is judged here, at format time, by
        # core's public validation rather than in the constructor.
        expr.validate()

        parts = ["CREATE SEQUENCE"]
        if expr.if_not_exists:
            parts.append("IF NOT EXISTS")
        parts.append(expr.sequence.to_sql()[0])

        if expr.start is not None:
            if not self.supports_sequence_start():
                raise UnsupportedFeatureError(
                    self.name,
                    "SEQUENCE START",
                    suggestion="This dialect has no START clause on sequences.",
                )
            parts.append(f"START WITH {expr.start}")
        if expr.increment is not None:
            if not self.supports_sequence_increment():
                raise UnsupportedFeatureError(
                    self.name,
                    "SEQUENCE INCREMENT",
                    suggestion=(
                        "This dialect has no INCREMENT BY clause on sequences."
                    ),
                )
            parts.append(f"INCREMENT BY {expr.increment}")
        if expr.minvalue is not None:
            if not self.supports_sequence_minvalue():
                raise UnsupportedFeatureError(
                    self.name,
                    "SEQUENCE MINVALUE",
                    suggestion=(
                        "Snowflake has no MINVALUE clause; its SEQUENCES view "
                        "reports MINIMUM_VALUE as not applicable."
                    ),
                )
        if expr.maxvalue is not None:
            if not self.supports_sequence_maxvalue():
                raise UnsupportedFeatureError(
                    self.name,
                    "SEQUENCE MAXVALUE",
                    suggestion=(
                        "Snowflake has no MAXVALUE clause; its SEQUENCES view "
                        "reports MAXIMUM_VALUE as not applicable."
                    ),
                )
        if expr.cycle or expr.no_cycle:
            if not self.supports_sequence_cycle():
                raise UnsupportedFeatureError(
                    self.name,
                    "SEQUENCE CYCLE",
                    suggestion=(
                        "Snowflake has no CYCLE clause; its SEQUENCES view reports "
                        "CYCLE_OPTION as not applicable. Neither CYCLE nor NO CYCLE "
                        "can be spelled."
                    ),
                )
        if expr.cache is not None or expr.no_cache:
            if not self.supports_sequence_cache():
                raise UnsupportedFeatureError(
                    self.name,
                    "SEQUENCE CACHE",
                    suggestion="Snowflake has no CACHE clause on sequences.",
                )
        if expr.order or expr.no_order:
            if not self.supports_sequence_order():
                raise UnsupportedFeatureError(
                    self.name,
                    "SEQUENCE ORDER",
                    suggestion="This dialect has no ORDER clause on sequences.",
                )
            parts.append("ORDER" if expr.order else "NOORDER")
        if expr.owned_by is not None:
            if not self.supports_sequence_owned_by():
                raise UnsupportedFeatureError(
                    self.name,
                    "SEQUENCE OWNED BY",
                    suggestion="Snowflake sequences are not owned by a table column.",
                )
            owner_table_sql, _ = expr.owned_by.table.to_sql()
            owner_column = self.format_identifier(expr.owned_by.column)
            parts.append(f"OWNED BY {owner_table_sql}.{owner_column}")

        return " ".join(parts), ()

    def format_drop_sequence_statement(
        self, expr: "DropSequenceStatement"
    ) -> Tuple[str, tuple]:
        """Format ``DROP SEQUENCE`` in Snowflake's grammar.

        Syntax (Snowflake SQL reference)::

            DROP SEQUENCE [ IF EXISTS ] <name> [ CASCADE | RESTRICT ]

        ``CASCADE`` / ``RESTRICT`` have no field on core's
        ``DropSequenceStatement`` and are not emitted; Snowflake accepts the
        words but does not act on them, so omitting them changes nothing.

        Raises:
            TypeError: ``expr.sequence`` is not a
                :class:`~rhosocial.activerecord.backend.expression.objects.Sequence`.
                A table would format its own name, producing a well-formed
                ``DROP SEQUENCE`` over that table's name.
        """
        from rhosocial.activerecord.backend.expression.objects import Sequence

        if not isinstance(expr.sequence, Sequence):
            raise TypeError(
                f"{type(expr).__name__}.sequence must be a Sequence, "
                f"got {type(expr.sequence).__name__}"
            )

        parts = ["DROP SEQUENCE"]
        if expr.if_exists:
            parts.append("IF EXISTS")
        parts.append(expr.sequence.to_sql()[0])
        return " ".join(parts), ()

    def format_alter_sequence_statement(
        self, expr: "AlterSequenceStatement"
    ) -> Tuple[str, tuple]:
        """Format ``ALTER SEQUENCE`` in Snowflake's grammar.

        Syntax (Snowflake SQL reference)::

            ALTER SEQUENCE [ IF EXISTS ] <name> RENAME TO <new_name>

            ALTER SEQUENCE [ IF EXISTS ] <name> [ SET ]
              [ INCREMENT [ BY ] [ = ] <sequence_interval> ]

            ALTER SEQUENCE [ IF EXISTS ] <name> SET
              [ { ORDER | NOORDER } ]
              [ COMMENT = '<string_literal>' ]

            ALTER SEQUENCE [ IF EXISTS ] <name> UNSET COMMENT

        ``RENAME TO`` and ``UNSET COMMENT`` have no field on core's
        ``AlterSequenceStatement``; ``IF EXISTS`` has none either, so it is
        never emitted.

        ``ALTER SEQUENCE`` cannot change the initial value: the reference's
        usage notes say the first value cannot be changed after creation, and
        the command has no ``START`` or ``RESTART`` clause. An expression asking
        for either is refused rather than formatted. The ``start`` refusal is
        answered by :meth:`supports_alter_sequence_start` -- the ALTER-side
        question, kept apart from the CREATE-side
        :meth:`supports_sequence_start` -- so the decision lives with the
        capability declaration rather than being hard-coded here. ``restart`` has
        no such probe and is refused directly, because no dialect in the tree
        varies it. Every other option is likewise answered by its probe:
        ``increment`` by :meth:`supports_sequence_increment`, ``order`` by
        :meth:`supports_sequence_order`, and ``minvalue``, ``maxvalue``,
        ``cycle``, ``cache`` and ``owned_by`` by the probes named after them,
        each deciding whether the option is refused or formatted.

        The two-spelling options carry one parameter per spelling (``cycle`` /
        ``no_cycle``, ``cache`` / ``no_cache``, ``order`` / ``no_order``); an
        unset pair formats nothing, and an explicit spelling whose probe
        answers ``False`` is refused by name. Snowflake has no ``CYCLE`` and no
        ``NO CYCLE`` and no ``CACHE`` and no ``NO CACHE``, so every spelling of
        those two pairs raises; ``ORDER`` and ``NOORDER`` are both accepted by
        the reference grammar and are formatted as written.

        Raises:
            TypeError: ``expr.sequence`` is not a
                :class:`~rhosocial.activerecord.backend.expression.objects.Sequence`.
                A table would format its own name, producing a well-formed
                ``ALTER SEQUENCE`` over that table's name.
            UnsupportedFeatureError: ``restart`` was requested -- Snowflake
                cannot change the initial value -- or ``start`` was requested
                and :meth:`supports_alter_sequence_start` refuses it, or an
                option the dialect cannot express was requested -- any of
                ``increment``, ``minvalue``, ``maxvalue``, ``cycle``/``no_cycle``,
                ``cache``/``no_cache``, ``order``/``no_order`` or ``owned_by``
                whose probe answers ``False``.
        """
        from rhosocial.activerecord.backend.expression.objects import Sequence

        if not isinstance(expr.sequence, Sequence):
            raise TypeError(
                f"{type(expr).__name__}.sequence must be a Sequence, "
                f"got {type(expr.sequence).__name__}"
            )

        # A malformed two-spelling option is judged here, at format time, by
        # core's public validation rather than in the constructor.
        expr.validate()

        parts = [f"ALTER SEQUENCE {expr.sequence.to_sql()[0]}"]

        if expr.restart is not None:
            raise UnsupportedFeatureError(
                self.name,
                "ALTER SEQUENCE RESTART",
                suggestion=(
                    "Snowflake cannot change a sequence's initial value after "
                    "creation; there is no RESTART clause. Drop and recreate "
                    "the sequence instead."
                ),
            )
        if expr.start is not None:
            if not self.supports_alter_sequence_start():
                raise UnsupportedFeatureError(
                    self.name,
                    "ALTER SEQUENCE START",
                    suggestion=(
                        "Snowflake cannot change a sequence's initial value after "
                        "creation; there is no START clause on ALTER SEQUENCE."
                    ),
                )
            parts.append(f"START WITH {expr.start}")
        if expr.minvalue is not None:
            if not self.supports_sequence_minvalue():
                raise UnsupportedFeatureError(
                    self.name,
                    "ALTER SEQUENCE MINVALUE",
                    suggestion=(
                        "Snowflake has no MINVALUE clause; its SEQUENCES view "
                        "reports MINIMUM_VALUE as not applicable."
                    ),
                )
        if expr.maxvalue is not None:
            if not self.supports_sequence_maxvalue():
                raise UnsupportedFeatureError(
                    self.name,
                    "ALTER SEQUENCE MAXVALUE",
                    suggestion=(
                        "Snowflake has no MAXVALUE clause; its SEQUENCES view "
                        "reports MAXIMUM_VALUE as not applicable."
                    ),
                )
        if expr.cycle or expr.no_cycle:
            if not self.supports_sequence_cycle():
                raise UnsupportedFeatureError(
                    self.name,
                    "ALTER SEQUENCE CYCLE",
                    suggestion=(
                        "Snowflake has no CYCLE clause; its SEQUENCES view reports "
                        "CYCLE_OPTION as not applicable. Neither CYCLE nor NO CYCLE "
                        "can be spelled."
                    ),
                )
        if expr.cache is not None or expr.no_cache:
            if not self.supports_sequence_cache():
                raise UnsupportedFeatureError(
                    self.name,
                    "ALTER SEQUENCE CACHE",
                    suggestion="Snowflake has no CACHE clause on sequences.",
                )
        if expr.owned_by is not None or expr.owned_by_none:
            if not self.supports_sequence_owned_by():
                raise UnsupportedFeatureError(
                    self.name,
                    "ALTER SEQUENCE OWNED BY",
                    suggestion="Snowflake sequences are not owned by a table column.",
                )
            if expr.owned_by is not None:
                owner_table_sql, _ = expr.owned_by.table.to_sql()
                owner_column = self.format_identifier(expr.owned_by.column)
                parts.append(f"OWNED BY {owner_table_sql}.{owner_column}")
            else:
                parts.append("OWNED BY NONE")

        if expr.increment is not None:
            if not self.supports_sequence_increment():
                raise UnsupportedFeatureError(
                    self.name,
                    "ALTER SEQUENCE INCREMENT",
                    suggestion=(
                        "This dialect has no INCREMENT BY clause on sequences."
                    ),
                )
            parts.append(f"INCREMENT BY {expr.increment}")
        if expr.order or expr.no_order:
            if not self.supports_sequence_order():
                raise UnsupportedFeatureError(
                    self.name,
                    "ALTER SEQUENCE ORDER",
                    suggestion="This dialect has no ORDER clause on sequences.",
                )
            parts.append("ORDER" if expr.order else "NOORDER")
        return " ".join(parts), ()

    def format_snowflake_nextval_expression(
        self, expr: "SnowflakeNextvalExpression"
    ) -> Tuple[str, tuple]:
        """Format ``<sequence>.NEXTVAL [AS <alias>]``.

        Snowflake reads a sequence's next value as a *pseudo-column* on the
        sequence (``seq.nextval``), not through the SQL-standard
        ``NEXT VALUE FOR`` and not through PostgreSQL's ``nextval('seq')``
        function form. The sequence name goes through
        :meth:`format_identifier`, so a quoted or namespaced name is written
        once, in the one place that knows how.

        https://docs.snowflake.com/en/sql-reference/functions/nextval
        """
        sql = f"{self.format_identifier(expr.sequence)}.NEXTVAL"
        if expr.alias:
            sql = f"{sql} AS {self.format_identifier(expr.alias)}"
        return sql, ()


__all__ = ["SnowflakeSequenceMixin"]
