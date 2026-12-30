# tests/rhosocial/activerecord_snowflake_test/feature/query/snowflake/test_snowflake_explain_result.py
"""Offline tests for the typed Snowflake EXPLAIN result.

These exercise the parse rule only: rows as the server documents them go in,
typed rows come out, and a shape that contradicts the statement is refused.
No connector is imported and no account is contacted. The live path -- one
``EXPLAIN`` against a real account -- belongs to CI, because the only local
database is the fakesnow (DuckDB) emulator, which cannot parse ``EXPLAIN`` at
all.

The two shapes are the whole subject:

* a bare ``EXPLAIN`` -- the **default**, TABULAR -- returns the ten plan
  columns;
* ``EXPLAIN USING TEXT`` / ``EXPLAIN USING JSON`` return one ``content``
  column.

Snowflake has no secondary indexes, so no index-usage verdict is asserted:
there is none to assert, and the class carries no method that would invent one.
"""

import pytest
from pydantic import ValidationError

from rhosocial.activerecord.backend.impl.snowflake.explain import (
    SnowflakeExplainFormat,
    SnowflakeExplainResult,
    SnowflakeExplainRow,
)

#: One TABULAR plan row in the spelling Snowflake documents. The camel-case
#: names are the service's own; ``parentOperators`` and the three counters carry
#: no underscores.
TABULAR_ROW = {
    "step": 1,
    "id": 0,
    "parentOperators": "[1]",
    "operation": "TableScan",
    "objects": "ANALYTICS.PUBLIC.ORDERS",
    "alias": "ORDERS",
    "expressions": "[]",
    "partitionsTotal": 12,
    "partitionsAssigned": 4,
    "bytesAssigned": 4096,
}

#: The same row as this backend's result pipeline delivers it: Snowflake upper-
#: cases unquoted identifiers and ``_process_result_set`` lower-cases them, so
#: the camel-case names lose their capitals on the way in.
LOWERED_TABULAR_ROW = {
    "step": 2,
    "id": 5,
    "parentoperators": "[0]",
    "operation": "Filter",
    "objects": "",
    "alias": "",
    "expressions": "[ORDERS.STATUS]",
    "partitionstotal": 12,
    "partitionsassigned": 1,
    "bytesassigned": 512,
}


def _tabular_sql():
    return "EXPLAIN SELECT * FROM ORDERS"


class TestTabularShape:
    """The default shape: one row per plan step, ten documented columns."""

    def test_documented_row_becomes_a_typed_row(self):
        result = SnowflakeExplainResult.create([TABULAR_ROW], _tabular_sql(), 0.25)

        assert isinstance(result.rows[0], SnowflakeExplainRow)
        row = result.rows[0]
        assert row.step == 1
        assert row.id == 0
        assert row.parent_operators == "[1]"
        assert row.operation == "TableScan"
        assert row.objects == "ANALYTICS.PUBLIC.ORDERS"
        assert row.alias == "ORDERS"
        assert row.expressions == "[]"
        assert row.partitions_total == 12
        assert row.partitions_assigned == 4
        assert row.bytes_assigned == 4096
        assert row.content is None
        assert row.is_content_row is False

    def test_a_bare_explain_is_the_tabular_default(self):
        result = SnowflakeExplainResult.create([TABULAR_ROW], _tabular_sql(), 0.1)

        assert result.format is SnowflakeExplainFormat.TABULAR
        assert result.is_tabular is True
        assert result.content is None

    def test_using_tabular_names_the_same_default(self):
        result = SnowflakeExplainResult.create(
            [TABULAR_ROW], "EXPLAIN USING TABULAR SELECT * FROM ORDERS", 0.1
        )

        assert result.format is SnowflakeExplainFormat.TABULAR

    def test_the_lowered_pipeline_spelling_is_accepted(self):
        """What ``fetch_all()`` actually delivers must parse."""
        result = SnowflakeExplainResult.create([LOWERED_TABULAR_ROW], _tabular_sql(), 0.1)

        row = result.rows[0]
        assert row.parent_operators == "[0]"
        assert row.partitions_total == 12
        assert row.partitions_assigned == 1
        assert row.bytes_assigned == 512

    def test_every_carried_column_is_reported(self):
        row = SnowflakeExplainRow(**TABULAR_ROW)

        assert row.tabular_columns == (
            "step",
            "id",
            "parent_operators",
            "operation",
            "objects",
            "alias",
            "expressions",
            "partitions_total",
            "partitions_assigned",
            "bytes_assigned",
        )

    def test_the_raw_rows_and_envelope_are_kept(self):
        result = SnowflakeExplainResult.create([TABULAR_ROW], _tabular_sql(), 0.25)

        assert result.raw_rows == [TABULAR_ROW]
        assert result.sql == _tabular_sql()
        assert result.duration == 0.25

    def test_several_steps_stay_several_rows(self):
        second = dict(TABULAR_ROW, step=2, id=1, operation="Result")
        result = SnowflakeExplainResult.create([TABULAR_ROW, second], _tabular_sql(), 0.1)

        assert [row.step for row in result.rows] == [1, 2]
        assert [row.operation for row in result.rows] == ["TableScan", "Result"]

    def test_an_empty_tabular_plan_is_an_empty_row_list(self):
        """No rows is a plan with nothing in it, not a parse failure."""
        result = SnowflakeExplainResult.create([], _tabular_sql(), 0.0)

        assert result.rows == []
        assert result.format is SnowflakeExplainFormat.TABULAR
        assert result.content is None


class TestTextShape:
    """``USING TEXT`` returns a single ``content`` cell."""

    def test_text_content_becomes_the_content_field(self):
        result = SnowflakeExplainResult.create(
            [{"content": "GlobalStats\n  TableScan ORDERS"}],
            "EXPLAIN USING TEXT SELECT * FROM ORDERS",
            0.1,
        )

        assert result.format is SnowflakeExplainFormat.TEXT
        assert result.is_tabular is False
        assert result.rows[0].content == "GlobalStats\n  TableScan ORDERS"
        assert result.rows[0].tabular_columns == ()
        assert result.content == "GlobalStats\n  TableScan ORDERS"

    def test_text_is_not_the_default_spelling(self):
        """A TEXT plan never renders bare, so its SQL always carries USING."""
        result = SnowflakeExplainResult.create(
            [{"content": "plan"}], "EXPLAIN USING TEXT SELECT * FROM ORDERS", 0.1
        )

        assert result.format is SnowflakeExplainFormat.TEXT
        assert result.sql.startswith("EXPLAIN USING TEXT")


class TestJsonShape:
    """``USING JSON`` also returns one ``content`` cell, holding a JSON document."""

    def test_json_plan_document_is_kept_verbatim(self):
        document = '{"GlobalStats":{"partitionsTotal":12}}'
        result = SnowflakeExplainResult.create(
            [{"content": document}], "EXPLAIN USING JSON SELECT * FROM ORDERS", 0.1
        )

        assert result.format is SnowflakeExplainFormat.JSON
        assert result.content == document

    def test_json_empty_plan_is_an_empty_row_list(self):
        result = SnowflakeExplainResult.create([], "EXPLAIN USING JSON SELECT * FROM ORDERS", 0.0)

        assert result.rows == []
        assert result.content is None


class TestUnexpectedShapesAreRefused:
    """A shape the statement does not name is a parser defect, not a plan."""

    def test_a_content_row_in_a_default_plan_is_refused(self):
        with pytest.raises(ValueError, match="TABULAR EXPLAIN result"):
            SnowflakeExplainResult.create([{"content": "text plan"}], _tabular_sql(), 0.1)

    def test_a_plan_column_in_a_text_result_is_refused(self):
        with pytest.raises(ValueError, match="single content column"):
            SnowflakeExplainResult.create(
                [TABULAR_ROW], "EXPLAIN USING TEXT SELECT * FROM ORDERS", 0.1
            )

    def test_a_text_row_without_content_is_refused(self):
        with pytest.raises(ValueError, match="unreadable"):
            SnowflakeExplainResult.create(
                [{"content": None}], "EXPLAIN USING TEXT SELECT * FROM ORDERS", 0.1
            )

    def test_an_unknown_column_spelling_is_refused(self):
        """``bytes`` is not this plan's column; ``bytesAssigned`` is."""
        with pytest.raises(ValidationError):
            SnowflakeExplainResult.create([dict(TABULAR_ROW, bytes=4096)], _tabular_sql(), 0.1)

    def test_an_unknown_using_format_is_refused_by_name(self):
        with pytest.raises(ValueError, match="EXPLAIN USING XML"):
            SnowflakeExplainResult.create([], "EXPLAIN USING XML SELECT 1", 0.1)

    def test_a_dangling_using_clause_is_refused(self):
        with pytest.raises(ValueError, match="names USING but no format"):
            SnowflakeExplainResult.create([], "EXPLAIN USING", 0.1)


class TestFormatReading:
    """``of_sql`` reads only this backend's own rendering."""

    @pytest.mark.parametrize(
        "sql, expected",
        [
            ("EXPLAIN SELECT 1", SnowflakeExplainFormat.TABULAR),
            ("EXPLAIN USING TABULAR SELECT 1", SnowflakeExplainFormat.TABULAR),
            ("EXPLAIN USING TEXT SELECT 1", SnowflakeExplainFormat.TEXT),
            ("EXPLAIN USING JSON SELECT 1", SnowflakeExplainFormat.JSON),
            ("  EXPLAIN USING JSON SELECT 1", SnowflakeExplainFormat.JSON),
        ],
    )
    def test_spelling_maps_to_a_format(self, sql, expected):
        assert SnowflakeExplainFormat.of_sql(sql) == expected

    def test_a_statement_that_is_not_an_explain_takes_the_default(self):
        """Only an EXPLAIN names a format; anything else reads as the default."""
        assert SnowflakeExplainFormat.of_sql("SELECT 1") is SnowflakeExplainFormat.TABULAR


class TestIndexUsageDoesNotApply:
    """No ``IndexUsage`` API exists here, because the engine has nothing to read."""

    @pytest.mark.parametrize(
        "name",
        ["analyze_index_usage", "is_full_scan", "is_index_used", "is_covering_index"],
    )
    def test_no_index_verdict_is_offered(self, name):
        assert not hasattr(SnowflakeExplainResult, name)

    def test_an_instance_offers_no_index_verdict_either(self):
        result = SnowflakeExplainResult.create([TABULAR_ROW], _tabular_sql(), 0.1)

        assert not hasattr(result, "analyze_index_usage")

    def test_pruning_facts_stay_plain_fields(self):
        """The counters are facts on the scan row, not an aggregate."""
        result = SnowflakeExplainResult.create([TABULAR_ROW], _tabular_sql(), 0.1)
        row = result.rows[0]

        assert row.partitions_total == 12
        assert row.partitions_assigned == 4
        assert row.partitions_assigned < row.partitions_total
        assert row.bytes_assigned == 4096
