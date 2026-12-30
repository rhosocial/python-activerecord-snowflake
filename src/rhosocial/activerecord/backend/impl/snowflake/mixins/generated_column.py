# src/rhosocial/activerecord/backend/impl/snowflake/mixins/generated_column.py
"""Snowflake generated column support mixin."""

from typing import TYPE_CHECKING, Tuple

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError

if TYPE_CHECKING:  # pragma: no cover
    from rhosocial.activerecord.backend.expression.statements import (
        ColumnDefinition,
        IdentityClause,
    )


class SnowflakeGeneratedColumnMixin:
    """Snowflake generated (computed) column support."""
    # Ungated: each member names its own independent probe (or is only a spelling).
    __capability_gate__ = False

    def format_identity_clause(self, expr: "IdentityClause") -> Tuple[str, tuple]:
        """Format Snowflake's ``IDENTITY(seed, step)`` column property.

        The reference grammar spells the property ``{ AUTOINCREMENT | IDENTITY }
        [ ( start_num , step_num ) | START <num> INCREMENT <num> ]
        [ { ORDER | NOORDER } ]``; this dialect formats the parenthesised
        ``IDENTITY`` spelling, which is the same shape SQL Server uses. Both
        values default to ``1``, the reference's own default.

        ``ORDER | NOORDER`` sits *after* the parenthesis group, not inside it:
        `` IDENTITY(1, 1) NOORDER``. The word comes from
        :meth:`identity_order_keyword` -- this dialect spells the negative form
        ``NOORDER``, one word -- and :meth:`supports_identity_order` gates it.

        Each two-spelling option carries one parameter per spelling --
        ``cycle`` / ``no_cycle``, ``cache`` / ``no_cache``, ``order`` /
        ``no_order``. An unset pair formats nothing; a requested spelling whose
        probe answers ``False`` is refused by name, and the two negative
        parameters are checked exactly like the positive ones, so
        ``no_cycle=True`` / ``no_cache=True`` / ``no_order=True`` are never
        silently dropped.

        The clause is gated option by option, exactly like core's SQL-standard
        formatter, so an option this dialect cannot express is refused by name
        rather than silently dropped:

        * :meth:`supports_identity_column` gates the clause as a whole;
        * :meth:`supports_identity_generation_always` gates ``ALWAYS``. This
          dialect answers ``False``: Snowflake has no ``GENERATED ALWAYS``
          form, and formatting ``IDENTITY`` for an ``ALWAYS`` request would
          downgrade its meaning (``ALWAYS`` rejects user-supplied values,
          ``IDENTITY`` accepts them), so the request is refused;
        * :meth:`supports_identity_start` / ``_increment`` gate the two
          parameters Snowflake does accept;
        * :meth:`supports_identity_order` gates the ``ORDER`` / ``NOORDER``
          tail Snowflake does accept;
        * :meth:`supports_identity_minvalue` / ``_maxvalue`` / ``_cycle`` /
          ``_cache`` gate the options Snowflake's grammar does not have.

        Raises:
            UnsupportedFeatureError: The dialect cannot express the clause, the
                requested generation mode, or one of the requested options.
        """
        # A malformed two-spelling option is judged here, at format time, by
        # core's public validation rather than in the constructor.
        expr.validate()
        if not self.supports_identity_column():
            raise UnsupportedFeatureError(
                self.name,
                "IDENTITY column",
                f"{self.name} does not support IDENTITY columns.",
            )
        generation = (expr.generation or "BY DEFAULT").upper()
        if generation == "ALWAYS" and not self.supports_identity_generation_always():
            raise UnsupportedFeatureError(
                self.name,
                "IDENTITY GENERATED ALWAYS",
                f"{self.name} cannot express GENERATED ALWAYS for an identity "
                f"column; only BY DEFAULT is available.",
            )
        if expr.start is not None and not self.supports_identity_start():
            raise UnsupportedFeatureError(
                self.name,
                "IDENTITY START",
                f"{self.name} does not support the START WITH identity option.",
            )
        if expr.increment is not None and not self.supports_identity_increment():
            raise UnsupportedFeatureError(
                self.name,
                "IDENTITY INCREMENT",
                f"{self.name} does not support the INCREMENT BY identity option.",
            )
        if expr.minvalue is not None and not self.supports_identity_minvalue():
            raise UnsupportedFeatureError(
                self.name,
                "IDENTITY MINVALUE",
                f"{self.name} does not support the MINVALUE identity option.",
            )
        if expr.maxvalue is not None and not self.supports_identity_maxvalue():
            raise UnsupportedFeatureError(
                self.name,
                "IDENTITY MAXVALUE",
                f"{self.name} does not support the MAXVALUE identity option.",
            )
        if (expr.cycle or expr.no_cycle) and not self.supports_identity_cycle():
            raise UnsupportedFeatureError(
                self.name,
                "IDENTITY CYCLE",
                f"{self.name} does not support the CYCLE identity option.",
            )
        if (expr.cache is not None or expr.no_cache) and not self.supports_identity_cache():
            raise UnsupportedFeatureError(
                self.name,
                "IDENTITY CACHE",
                f"{self.name} does not support the CACHE identity option.",
            )
        if (expr.order or expr.no_order) and not self.supports_identity_order():
            raise UnsupportedFeatureError(
                self.name,
                "IDENTITY ORDER",
                f"{self.name} does not support the ORDER identity option.",
            )
        start = expr.start if expr.start is not None else 1
        increment = expr.increment if expr.increment is not None else 1
        sql = f" IDENTITY({start}, {increment})"
        if expr.order or expr.no_order:
            # Snowflake's tail follows the parenthesis group:
            # IDENTITY [ ( start , step ) ] [ ORDER | NOORDER ].
            sql += f" {self.identity_order_keyword(expr.order)}"
        return sql, ()

    def identity_order_keyword(self, order: bool) -> str:
        """Snowflake spells the negative order setting ``NOORDER``, one word.

        Core's hook defaults to the SQL-standard ``ORDER`` / ``NO ORDER``; the
        reference's identity tail is ``[ { ORDER | NOORDER } ]``, so this
        dialect overrides the spelling hook and the formatter above keeps the
        gating. Placed beside the formatter because both are the identity
        clause's Snowflake grammar; ``SnowflakeGeneratedColumnMixin`` precedes
        ``IdentityColumnMixin`` in the dialect's base list, so this override
        wins.

        Core's cache spelling hook was split (``identity_cache_keyword`` now
        spells positive counts only and ``identity_no_cache_keyword`` carries
        the negative); this dialect overrides neither, because it declares no
        cache support at all and refuses both spellings before any hook is
        consulted. The order hook's signature is unchanged, so this override
        still attaches where the formatter calls it.

        https://docs.snowflake.com/en/sql-reference/sql/create-table
        """
        return "ORDER" if order else "NOORDER"

    def supports_generated_columns(self) -> bool:
        """Snowflake supports generated (computed) columns."""
        return True

    def supports_stored_generated_columns(self) -> bool:
        """Snowflake generated columns are virtual only; STORED is unsupported."""
        return False

    def supports_virtual_generated_columns(self) -> bool:
        """Snowflake exposes generated columns as virtual columns."""
        return True

    def format_column_definition(self, expr: "ColumnDefinition") -> Tuple[str, tuple]:
        """Format one column, placing an auto-increment key as ``IDENTITY``.

        Core formats a primary-key branch's ``is_auto_increment`` only where
        that dialect's grammar carries the marker *inside* the constraint
        (SQLite's ``PRIMARY KEY AUTOINCREMENT``).  Snowflake's ``IDENTITY`` is
        a column property instead: the reference grammar puts
        ``{ AUTOINCREMENT | IDENTITY } [ ( <start_num> , <step_num> ) ]``
        after the data type and *before* the inline constraints, so appending
        it to the formatted ``PRIMARY KEY`` would be the wrong grammar.

        The values are the reference's own defaults, ``IDENTITY(1, 1)``, and
        the generic flag carries no start or step to preserve.  Every other
        part of the column -- attributes, constraints, generated expression,
        comment -- is formatted in the shared order, so only the position of
        the identity property differs.

        https://docs.snowflake.com/en/sql-reference/sql/create-table
        """
        all_params = []
        type_sql, _ = expr.data_type.to_sql()
        col_sql = f"{self.format_identifier(expr.name)} {type_sql}"

        attr_sql, attr_params = self.format_column_attributes(expr)
        col_sql += attr_sql
        all_params.extend(attr_params)
        for constraint in expr.constraints:
            suffix, params = self.format_column_constraint(constraint)
            col_sql += suffix
            all_params.extend(params)

        if expr.generated_expression is not None:
            gen_sql, gen_params = expr.generated_expression.to_sql()
            col_sql += gen_sql
            all_params.extend(gen_params)

        if expr.comment is not None:
            comment_sql, comment_params = self.format_column_comment_clause(expr.comment)
            col_sql += comment_sql
            all_params.extend(comment_params)
        return col_sql, tuple(all_params)


__all__ = ['SnowflakeGeneratedColumnMixin']
