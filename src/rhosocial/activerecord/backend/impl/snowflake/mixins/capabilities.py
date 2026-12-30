# src/rhosocial/activerecord/backend/impl/snowflake/mixins/capabilities.py
"""Snowflake capability detection mixin."""
from typing import TYPE_CHECKING, Tuple

if TYPE_CHECKING:  # pragma: no cover
    from rhosocial.activerecord.backend.expression.statements import (
        ExplainStatement,
        ModifyColumnAction,
    )


class SnowflakeCapabilityMixin:
    """Snowflake capability detection.

    Aggregated capability checks for Snowflake features.
    """
    # Container: a statement / type aggregation, not one capability question.
    __capability_kind__ = "container"

    def supports_cte(self) -> bool:
        """Snowflake supports CTEs including recursive CTEs."""
        return True

    def supports_recursive_cte(self) -> bool:
        """Snowflake supports recursive CTEs."""
        return True

    def supports_materialized_cte(self) -> bool:
        """Snowflake has no ``MATERIALIZED`` / ``NOT MATERIALIZED`` CTE hint.

        The reference grammar for the WITH clause is
        ``<cte_name> [ ( <cte_column_list> ) ] AS ( SELECT ... )``, and the
        recursive form adds only ``[ RECURSIVE ]``; whether a CTE is
        materialised is the optimizer's decision, with no user-level hint.
        Core's shared CTE formatter reads this probe and refuses either
        spelling by name instead of formatting a hint the server rejects.

        https://docs.snowflake.com/en/sql-reference/constructs/with
        """
        return False

    def supports_window_functions(self) -> bool:
        """Snowflake supports window functions."""
        return True

    def supports_json_operations(self) -> bool:
        """Snowflake supports JSON via VARIANT type."""
        return True

    def supports_merge(self) -> bool:
        """Snowflake supports MERGE INTO with complex conditions."""
        return True

    def supports_qualify_clause(self) -> bool:
        """Snowflake supports QUALIFY clause for window function filtering."""
        return True

    def supports_upsert(self) -> bool:
        """Snowflake supports upsert via MERGE."""
        return True

    def supports_on_conflict_clause(self) -> bool:
        """False: Snowflake has no ON CONFLICT clause; upsert is MERGE."""
        return False

    def supports_on_conflict_target(self) -> bool:
        return False

    def supports_on_conflict_do_nothing(self) -> bool:
        return False

    def supports_on_conflict_do_update(self) -> bool:
        return False

    def supports_on_conflict_update_where(self) -> bool:
        return False


    def supports_explain(self) -> bool:
        """Snowflake supports EXPLAIN."""
        return True

    # Snowflake's grammar is ``EXPLAIN [ USING { TABULAR | JSON | TEXT } ]
    # <statement>``. **TABULAR is the default**: a bare ``EXPLAIN`` returns the
    # structured plan -- columns ``step, id, parentOperators, operation,
    # objects, alias, expressions, partitionsTotal, partitionsAssigned,
    # bytesAssigned`` -- and neither TEXT nor JSON is what the server does when
    # asked for nothing. ``USING TEXT`` and ``USING JSON`` each return a single
    # ``content`` column instead; ``USING TABULAR`` asks for the default shape
    # explicitly, which is why a bare ``EXPLAIN`` and ``USING TABULAR`` are
    # interchangeable.
    #
    # The shared formatter spells formats the PostgreSQL way (``FORMAT <NAME>``)
    # and appends tails Snowflake does not accept, so this dialect supplies its
    # own ``format_explain_statement`` below. There is no ``supports_*`` probe
    # for the default shape: core's ``ExplainFormat`` vocabulary has no member
    # for it (a caller asking for nothing gets it), so only TEXT and JSON have
    # format switches, and both must be formatted with their ``USING`` clause --
    # TEXT is not the spelling of the default. The option switches answer False;
    # the format switches answer for the ``USING`` spellings that exist.
    #
    # https://docs.snowflake.com/en/sql-reference/sql/explain
    def supports_explain_analyze(self) -> bool:
        """Snowflake has no ``EXPLAIN ANALYZE``; it never executes the query."""
        return False

    def supports_explain_verbose(self) -> bool:
        """Snowflake has no ``VERBOSE`` tail."""
        return False

    def supports_explain_costs(self) -> bool:
        """Snowflake has no ``COSTS`` option."""
        return False

    def supports_explain_buffers(self) -> bool:
        """Snowflake has no ``BUFFERS`` option."""
        return False

    def supports_explain_timing(self) -> bool:
        """Snowflake has no ``TIMING`` option."""
        return False

    def supports_explain_settings(self) -> bool:
        """Snowflake has no ``SETTINGS`` option."""
        return False

    def supports_explain_wal(self) -> bool:
        """Snowflake has no ``WAL`` option."""
        return False

    def supports_explain_format_text(self) -> bool:
        """Snowflake writes ``EXPLAIN USING TEXT``.

        The switch answers whether the *spelling exists*, not whether it is what
        a bare ``EXPLAIN`` does. Snowflake's default is TABULAR, so a TEXT
        request must carry its ``USING`` clause; the formatter below formats it.
        """
        return True

    def supports_explain_format_json(self) -> bool:
        """Snowflake writes ``EXPLAIN USING JSON``."""
        return True

    def supports_explain_format_xml(self) -> bool:
        """Snowflake has no XML explain format."""
        return False

    def supports_explain_format_yaml(self) -> bool:
        """Snowflake has no YAML explain format."""
        return False

    def supports_explain_format_tree(self) -> bool:
        """Snowflake has no TREE explain format."""
        return False

    def supports_explain_format_traditional(self) -> bool:
        """Snowflake has no TRADITIONAL explain format."""
        return False

    def format_explain_statement(self, expr: "ExplainStatement") -> Tuple[str, tuple]:
        """Format ``EXPLAIN [USING TEXT|JSON] <statement>`` for Snowflake.

        A bare ``EXPLAIN`` is the default shape -- TABULAR -- and the one the
        result type reads as ``SnowflakeExplainFormat.TABULAR``. ``TEXT`` and
        ``JSON`` are *not* the default and each needs its own ``USING`` clause:
        formatting either one bare would return the tabular plan under a name
        that says otherwise. Every option Snowflake's grammar lacks is refused
        by name rather than dropped.
        """
        from rhosocial.activerecord.backend.dialect.exceptions import (
            UnsupportedFeatureError,
        )
        from rhosocial.activerecord.backend.expression.statements import (
            ExplainFormat,
            ExplainType,
        )

        statement_sql, statement_params = expr.statement.to_sql()
        options = expr.options
        if options is None:
            return f"EXPLAIN {statement_sql}", statement_params

        if options.type == ExplainType.ANALYZE or options.analyze:
            raise UnsupportedFeatureError(self.name, "EXPLAIN ANALYZE")
        if not options.costs:
            raise UnsupportedFeatureError(self.name, "EXPLAIN COSTS")
        if options.buffers:
            raise UnsupportedFeatureError(self.name, "EXPLAIN BUFFERS")
        if options.verbose:
            raise UnsupportedFeatureError(self.name, "EXPLAIN VERBOSE")
        if options.timing:
            raise UnsupportedFeatureError(self.name, "EXPLAIN TIMING")
        if options.settings:
            raise UnsupportedFeatureError(self.name, "EXPLAIN SETTINGS")
        if options.wal:
            raise UnsupportedFeatureError(self.name, "EXPLAIN WAL")

        fmt = options.format
        if fmt is ExplainFormat.JSON:
            return f"EXPLAIN USING JSON {statement_sql}", statement_params
        if fmt is ExplainFormat.TEXT:
            return f"EXPLAIN USING TEXT {statement_sql}", statement_params
        if fmt is not None:
            raise UnsupportedFeatureError(
                self.name, f"EXPLAIN FORMAT {fmt.value}"
            )
        return f"EXPLAIN {statement_sql}", statement_params

    def supports_advanced_grouping(self) -> bool:
        """Snowflake supports GROUPING SETS, ROLLUP, CUBE."""
        return True

    def supports_arrays(self) -> bool:
        """Snowflake supports ARRAY type natively."""
        return True

    def supports_views(self) -> bool:
        """Snowflake supports views."""
        return True

    def supports_create_or_replace_view(self) -> bool:
        """Snowflake supports CREATE OR REPLACE VIEW."""
        return True

    def supports_if_not_exists_view(self) -> bool:
        """Snowflake supports CREATE VIEW IF NOT EXISTS.

        The reference grammar carries ``[ IF NOT EXISTS ]`` after ``VIEW``.
        ``OR REPLACE`` and ``IF NOT EXISTS`` are mutually exclusive, which
        core's create-view formatter does not pair; this dialect advertises
        both clauses individually.

        https://docs.snowflake.com/en/sql-reference/sql/create-view
        """
        return True

    def supports_if_exists_view(self) -> bool:
        """Snowflake supports DROP VIEW IF EXISTS.

        The reference grammar is ``DROP VIEW [ IF EXISTS ] <name>``.

        https://docs.snowflake.com/en/sql-reference/sql/drop-view
        """
        return True

    def supports_introspection(self) -> bool:
        """Snowflake supports introspection."""
        return True

    # --- DML RETURNING ------------------------------------------------------
    #
    # Snowflake has no DML ``RETURNING`` clause.  The connector version is not a
    # proxy for one: ``LAST_QUERY_ID()`` plus ``RESULT_SCAN`` is the nearest
    # mechanism, and an ``INSERT`` leaves only the inserted row count there, not
    # the new row.  These three probes answered True from version 7.32.0 in an
    # earlier revision; they now answer the engine's actual grammar so a
    # formatter cannot emit a clause the server rejects.  The insert-return
    # policy lives in ``suggestion.dml_returning_suggestion`` (FOLLOW_UP when a
    # unique key exists, otherwise no return).

    def supports_returning_insert(self) -> bool:
        """Snowflake has no ``INSERT ... RETURNING``."""
        return False

    def supports_returning_update(self) -> bool:
        """Snowflake has no ``UPDATE ... RETURNING``."""
        return False

    def supports_returning_delete(self) -> bool:
        """Snowflake has no ``DELETE ... RETURNING``."""
        return False

    def supports_filter_clause(self) -> bool:
        """Snowflake supports FILTER clause."""
        return True

    def supports_constraints(self) -> bool:
        """Snowflake supports constraints (PK, FK, UNIQUE, NOT NULL, CHECK)."""
        return True

    def supports_sequence(self) -> bool:
        """Snowflake supports sequence objects.

        The master switch core's sequence formatters consult first. It is
        singular: core asks ``supports_sequence()``, and a probe spelled
        ``supports_sequences`` is never read, so the plural name this dialect
        used to carry left every sequence statement refusing for a spelling
        mismatch rather than a decision.
        """
        return True

    def supports_create_sequence(self) -> bool:
        """Snowflake supports ``CREATE SEQUENCE``."""
        return True

    def supports_drop_sequence(self) -> bool:
        """Snowflake supports ``DROP SEQUENCE``."""
        return True

    def supports_alter_sequence(self) -> bool:
        """Snowflake supports ``ALTER SEQUENCE``."""
        return True

    def supports_sequence_if_not_exists(self) -> bool:
        """Snowflake supports ``CREATE SEQUENCE IF NOT EXISTS``."""
        return True

    def supports_sequence_if_exists(self) -> bool:
        """Snowflake supports ``DROP SEQUENCE IF EXISTS``."""
        return True

    def supports_sequence_start(self) -> bool:
        """Snowflake supports the ``START WITH`` sequence option."""
        return True

    def supports_alter_sequence_start(self) -> bool:
        """Whether ``ALTER SEQUENCE`` accepts the ``START`` option.

        Snowflake does not. ``ALTER SEQUENCE`` cannot change a sequence's
        initial value after creation -- the reference's usage notes say so, and
        the command has neither a ``START`` nor a ``RESTART`` clause. The
        CREATE-side ``START`` is legal, so :meth:`supports_sequence_start`
        answers a different question and cannot stand in for this one.

        Stated explicitly rather than left to the shared default, because the
        direction of that default is what keeps the dialect honest: a probe
        answering ``True`` by default would let a formatter emit ``START`` on
        ``ALTER SEQUENCE`` and hand the server SQL it rejects. ``False`` fails
        closed.
        """
        return False

    def supports_sequence_increment(self) -> bool:
        """Snowflake supports the ``INCREMENT BY`` sequence option."""
        return True

    def supports_sequence_minvalue(self) -> bool:
        """Snowflake has no ``MINVALUE`` clause.

        Its own ``SEQUENCES`` metadata view reports ``MINIMUM_VALUE`` as "Not
        applicable for Snowflake".
        """
        return False

    def supports_sequence_maxvalue(self) -> bool:
        """Snowflake has no ``MAXVALUE`` clause.

        Its own ``SEQUENCES`` metadata view reports ``MAXIMUM_VALUE`` as "Not
        applicable for Snowflake".
        """
        return False

    def supports_sequence_cycle(self) -> bool:
        """Snowflake has no ``CYCLE`` clause.

        Its own ``SEQUENCES`` metadata view reports ``CYCLE_OPTION`` as "Not
        applicable for Snowflake".
        """
        return False

    def supports_sequence_cache(self) -> bool:
        """Snowflake has no ``CACHE`` clause on sequences."""
        return False

    def supports_sequence_order(self) -> bool:
        """Snowflake supports ``ORDER`` / ``NOORDER``."""
        return True

    def supports_sequence_owned_by(self) -> bool:
        """Snowflake sequences are not owned by a table column."""
        return False

    # --- Identity columns -------------------------------------------------
    #
    # Snowflake's column property is ``{ AUTOINCREMENT | IDENTITY }`` with an
    # optional ``( start_num , step_num )`` pair (or the ``START <num>
    # INCREMENT <num>`` spelling) and an optional ``ORDER | NOORDER`` tail; the
    # two keywords are synonyms. There is no ``GENERATED { ALWAYS | BY DEFAULT }
    # AS IDENTITY`` form, and no MINVALUE, MAXVALUE, CYCLE or CACHE. The
    # reference is the CREATE TABLE grammar:
    # https://docs.snowflake.com/en/sql-reference/sql/create-table

    def supports_identity_column(self) -> bool:
        """Snowflake accepts an ``IDENTITY(seed, step)`` column property.

        The reference grammar spells the property ``{ AUTOINCREMENT | IDENTITY }
        [ ( start_num , step_num ) | START <num> INCREMENT <num> ]``; this
        dialect formats the parenthesised ``IDENTITY`` spelling. The bare
        ``AUTOINCREMENT`` keyword is the same mechanism and is deliberately not
        answered by :meth:`supports_auto_increment_column`, which answers for
        core's separate parameterless marker.
        """
        return True

    def supports_identity_generation_always(self) -> bool:
        """Snowflake cannot express ``GENERATED ALWAYS``.

        Its column property is ``IDENTITY``, which permits manually inserted
        values -- the reference warns that a manual insert can collide with a
        generated value, which is ``BY DEFAULT`` semantics. ``ALWAYS``, where
        the server refuses user-supplied values, has no spelling at all, so the
        formatter refuses it rather than formatting a downgraded clause.
        """
        return False

    def supports_identity_start(self) -> bool:
        """Snowflake's ``IDENTITY`` accepts the start value.

        Both reference spellings carry it: ``IDENTITY( <start_num> , <step_num>
        )`` and ``IDENTITY START <num> INCREMENT <num>``. This dialect formats
        the parenthesised form.
        """
        return True

    def supports_identity_increment(self) -> bool:
        """Snowflake's ``IDENTITY`` accepts the step/increment value.

        See :meth:`supports_identity_start` for the two reference spellings.
        """
        return True

    def supports_identity_minvalue(self) -> bool:
        """Snowflake's ``IDENTITY`` has no ``MINVALUE`` option.

        The reference grammar gives the property exactly two parameter
        spellings -- the ``( start_num , step_num )`` pair and ``START <num>
        INCREMENT <num>`` -- plus ``ORDER | NOORDER``. There is no minimum-value
        clause to format, so a request is refused rather than dropped.
        """
        return False

    def supports_identity_maxvalue(self) -> bool:
        """Snowflake's ``IDENTITY`` has no ``MAXVALUE`` option.

        See :meth:`supports_identity_minvalue` for the reference grammar.
        """
        return False

    def supports_identity_cycle(self) -> bool:
        """Snowflake's ``IDENTITY`` has no ``CYCLE`` option.

        See :meth:`supports_identity_minvalue` for the reference grammar.
        """
        return False

    def supports_identity_order(self) -> bool:
        """Snowflake's ``IDENTITY`` accepts the ``ORDER`` / ``NOORDER`` tail.

        The column property's reference grammar ends with ``[ { ORDER | NOORDER
        } ]`` -- *after* the ``( start_num , step_num )`` / ``START <num>
        INCREMENT <num>`` group, not inside it -- and the negative spelling is
        one word:

            { AUTOINCREMENT | IDENTITY }
              [ { ( <start_num> , <step_num> ) | START <num> INCREMENT <num> } ]
              [ { ORDER | NOORDER } ]

        Two independent reference pages carry the tail: the column definition
        on the ``CREATE TABLE`` page, and ``tableColumnAction`` on the
        ``ALTER TABLE`` page. The formatter spells the negative form through
        :meth:`identity_order_keyword`, which this dialect overrides to
        ``NOORDER``; the keyword belongs after the parenthesis group.

        https://docs.snowflake.com/en/sql-reference/sql/create-table
        https://docs.snowflake.com/en/sql-reference/sql/alter-table
        """
        return True

    def supports_identity_cache(self) -> bool:
        """Snowflake's ``IDENTITY`` has no ``CACHE`` option.

        The reference grammar gives the property exactly two parameter
        spellings -- the ``( start_num , step_num )`` pair and ``START <num>
        INCREMENT <num>`` -- plus ``ORDER | NOORDER``. There is no cache clause
        to format, so a request is refused rather than dropped. See
        :meth:`supports_identity_order` for the two reference pages.
        """
        return False

    def supports_auto_increment_column(self) -> bool:
        """Snowflake has no bare ``AUTO_INCREMENT`` marker.

        Snowflake's keyword is ``AUTOINCREMENT`` -- one word, no underscore --
        and it is a *synonym of* ``IDENTITY``, so like ``IDENTITY`` it carries
        the ``( start_num , step_num )`` / ``START ... INCREMENT ...`` /
        ``ORDER`` tail. Core's parameterless ``AutoIncrementClause`` formats the
        two-word ``AUTO_INCREMENT`` spelling, which is not in Snowflake's
        grammar, so the probe answers ``False`` and the marker is refused.
        Parameterised key generation is carried by ``IdentityClause`` and
        formatted as ``IDENTITY(seed, step)``.
        """
        return False

    def supports_explicit_inner_join(self) -> bool:
        """Snowflake supports explicit INNER JOIN syntax."""
        return True

    def supports_modify_column(self) -> bool:
        """Snowflake supports ALTER TABLE MODIFY COLUMN."""
        return True

    def supports_if_exists_table(self) -> bool:
        """Snowflake supports DROP TABLE IF EXISTS.

        The reference grammar is ``DROP TABLE [ IF EXISTS ] <name>
        [ CASCADE | RESTRICT ]``.

        https://docs.snowflake.com/en/sql-reference/sql/drop-table
        """
        return True

    def supports_drop_table_cascade(self) -> bool:
        """Snowflake does not support standard CASCADE for DROP TABLE."""
        return False

    def supports_alter_column_type(self) -> bool:
        """Snowflake changes a column type in place via MODIFY COLUMN."""
        return True

    def alter_column_type_action(self, old_col, new_col):
        """Create the in-place type-change action (MODIFY COLUMN)."""
        from rhosocial.activerecord.backend.expression.statements import ModifyColumnAction

        return ModifyColumnAction(self, column=new_col)

    def format_modify_column_action(self, expr: "ModifyColumnAction") -> Tuple[str, tuple]:
        """Format Snowflake ALTER TABLE ... MODIFY COLUMN <col> <type>.

        The MODIFY path re-spells the column's inline constraint list, which
        Snowflake accepts on a column type change: NOT NULL, NULL and DEFAULT.
        The other kinds cannot ride this action and are not formatted here; the
        original list is not filtered down to these three (a PK is skipped, not
        refused) because this is a *re-spelling* of an already-validated column,
        not a new declaration.
        """
        from rhosocial.activerecord.backend.expression.statements import (
            ColumnDefaultConstraint,
            ColumnNotNullConstraint,
            ColumnNullableConstraint,
        )

        col = expr.column
        type_sql, _ = self.format_data_type(col.data_type)
        parts = [type_sql]
        for c in col.constraints:
            branch = c.branch
            if isinstance(branch, ColumnNotNullConstraint):
                parts.append("NOT NULL")
            elif isinstance(branch, ColumnNullableConstraint):
                parts.append("NULL")
            elif isinstance(branch, ColumnDefaultConstraint) and branch.value is not None:
                from rhosocial.activerecord.backend.expression.value_types import (
                    Parameter,
                )

                # A DDL position accepts no bind parameters: the value has to
                # be written into the statement text, escaped and quoted the
                # way ``DEFAULT`` does everywhere else. Without ``inline=True``
                # this formats ``DEFAULT %s`` and discards the parameters,
                # which is an unexecutable column re-specification.
                value_sql, _ = Parameter(self, branch.value, inline=True).to_sql()
                parts.append(f"DEFAULT {value_sql}")
        spec = " ".join(parts)
        return f"MODIFY COLUMN {self.format_identifier(col.name)} {spec}", ()

    def supports_alter_column_default(self) -> bool:
        """Snowflake spells DROP DEFAULT and a sequence-only SET DEFAULT.

        The reference grammar for ``ALTER TABLE ... ALTER COLUMN`` carries both
        as native column actions::

            [ COLUMN ] <col1_name> DROP DEFAULT
            [ COLUMN ] <col1_name> SET DEFAULT <seq_name>.NEXTVAL

        so the clause exists and the probe answers ``True``. ``SET DEFAULT`` is
        narrower than core's action, though: the same reference lists "Change
        the default for a column, unless the default is a sequence" and "Add a
        default for a column" as unsupported, and the usage notes say the column
        must already have a sequence default. Adding a default, or replacing a
        non-sequence one, needs the full column re-specification ``MODIFY
        COLUMN <col> <type> [ DEFAULT <value> ] ...``, which carries the type an
        ``ALTER COLUMN`` action does not. The formatter refuses that request by
        name instead of formatting a ``SET DEFAULT`` the server rejects.

        https://docs.snowflake.com/en/sql-reference/sql/alter-table-column
        """
        return True

    def supports_alter_column_nullability(self) -> bool:
        """Snowflake changes nullability on the column itself.

        The reference grammar carries it as one ``ALTER COLUMN`` action --
        ``[ COLUMN ] <col1_name> { [ SET ] NOT NULL | DROP NOT NULL }`` -- and
        the action table lists "Change the nullability of a column (i.e. ``SET
        NOT NULL`` or ``DROP NOT NULL``)" as supported. Core formats exactly
        those two spellings, so the probe answers ``True``.

        Runtime data state can still make a valid request fail: setting
        ``NOT NULL`` errors when the column holds NULLs, and ARRAY, OBJECT and
        VARIANT columns cannot be set ``NOT NULL`` unless the table is empty.
        Those are the server's evaluation of an existing clause, not an absent
        spelling.

        https://docs.snowflake.com/en/sql-reference/sql/alter-table-column
        """
        return True

    def supports_json_type(self) -> bool:
        """Snowflake stores semi-structured values in VARIANT.

        VARIANT is its JSON type, so the JSON path operations exist even though
        the arrow operators and JSON_TABLE do not.

        Declared here rather than in SnowflakeVariantMixin: the core JSONMixin
        comes earlier in the MRO than that mixin does, so a probe written there
        is dead code and the core's False is what a caller sees.
        """
        return True

    def format_json_function_expression(self, expr) -> Tuple[str, tuple]:
        """Format a JSON path with GET_PATH.

        GET_PATH takes a variant path — ``a.b[0]`` — where the shared jsonpath
        syntax leads with ``$.``, so the leading marker goes and the notation
        after it is the same. ``->`` yields the VARIANT GET_PATH returns;
        ``->>`` casts to VARCHAR, which is what that operator means elsewhere.
        """
        from ....expression import bases

        if isinstance(expr.column, bases.BaseExpression):
            col_sql, col_params = expr.column.to_sql()
        else:
            col_sql, col_params = self.format_identifier(str(expr.column)), ()

        literal = self.format_literal(_variant_path(expr.path))
        if expr.operation == "->>":
            sql = f"GET_PATH({col_sql}, {literal})::VARCHAR"
        else:
            sql = f"GET_PATH({col_sql}, {literal})"

        if expr.alias:
            sql = f"{sql} AS {self.format_identifier(expr.alias)}"
        return sql, col_params

    def format_json_arrow_expression(self, expr) -> Tuple[str, tuple]:
        """Snowflake has no ``->`` operator, so ARROW mode is refused.

        The caller asked for a spelling this server does not have. Emitting the
        arrow token anyway would be a syntax error rather than a wrong answer,
        so the refusal with a route forward is the useful form.
        """
        from ....dialect.exceptions import UnsupportedFeatureError

        raise UnsupportedFeatureError(
            dialect_name=type(self).__name__,
            feature_name="the -> and ->> JSON operators",
            suggestion=(
                "Snowflake has no arrow operators for JSON. Use "
                "JSONPathMode.FUNCTION, or AUTO, which falls back to GET_PATH."
            ),
        )



def _variant_path(path: str) -> str:
    """Convert a shared jsonpath to Snowflake's variant path notation.

    ``GET_PATH`` takes ``a.b[0]`` where jsonpath is ``$.a.b[0]``: the same
    notation behind a leading marker it does not use. A quoted segment keeps
    its quotes, since that is how a key containing a dot is written.
    """
    text = str(path or "").strip()
    if text.startswith("$."):
        return text[2:]
    if text == "$":
        return ""
    return text

__all__ = ['SnowflakeCapabilityMixin']
