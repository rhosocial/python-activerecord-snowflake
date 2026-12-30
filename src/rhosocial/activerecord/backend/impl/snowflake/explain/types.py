# src/rhosocial/activerecord/backend/impl/snowflake/explain/types.py
"""Typed results for Snowflake ``EXPLAIN``.

Snowflake's grammar is::

    EXPLAIN [ USING { TABULAR | JSON | TEXT } ] <statement>

**TABULAR is the default.** A bare ``EXPLAIN`` returns the structured plan, and
that is what the dialect formats when the caller names no format. ``USING
TABULAR`` asks for the same shape explicitly. ``USING JSON`` and ``USING TEXT``
each return a single ``content`` column instead.

The two shapes are carried by one row model
-------------------------------------------
:class:`SnowflakeExplainRow` keeps both shapes as optional fields, because the
caller asked one question ("what plan did the server return") and the answer's
shape is a property of the format, not of the API. A TABULAR row fills the ten
plan columns; a TEXT/JSON row fills ``content`` alone. Exactly one of the two
groups is populated for any plan the server produces.

The shape the result claims is read from the SQL that produced it, so a
mismatch between the claimed format and the rows is a parser defect and is
refused rather than papered over. An unknown column spelling is refused the
same way: the column map covers the documented spelling, the lower-cased
spelling this backend's result pipeline produces, and the model's own field
names, and nothing else.

Index usage does not apply to Snowflake
---------------------------------------
Snowflake has no secondary indexes, no B-tree, no covering index and no second
lookup into a row store to fetch the remaining columns. Data lives in columnar
micro-partitions that the optimizer prunes by metadata, optionally clustered by
``CLUSTER BY``. An ``IndexUsage`` verdict would therefore be invented rather
than read from the plan, so :class:`SnowflakeExplainResult` deliberately does
not implement ``analyze_index_usage`` -- and neither do ``is_full_scan``,
``is_index_used`` or ``is_covering_index``, which would answer the same
fabricated question.

What the plan does say about pruning is a fact, not a verdict: each TABULAR
scan row carries ``partitions_total``, ``partitions_assigned`` and
``bytes_assigned``. They are plain fields on the row. No aggregate is offered:
a join plan repeats the counters a scan row shares with its parents, so summing
them would count the same work more than once. Read the scan rows.

Reference: https://docs.snowflake.com/en/sql-reference/sql/explain
"""

from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, model_validator
from rhosocial.activerecord.backend.explain.types import BaseExplainResult

__all__ = [
    "SnowflakeExplainFormat",
    "SnowflakeExplainResult",
    "SnowflakeExplainRow",
]


class SnowflakeExplainFormat(str, Enum):
    """Which ``USING`` spelling produced a plan.

    ``TABULAR`` also stands for the bare ``EXPLAIN`` the dialect formats when no
    format is named, because that is the server's default. The enum is this
    backend's own vocabulary: core's :class:`ExplainFormat` carries the
    ``FORMAT``-style names (``TEXT``, ``JSON``, ...) and has no member for the
    default table shape.
    """

    #: A member *is* the word it carries; see ``SortDirection.__str__``.
    __str__ = str.__str__

    TABULAR = "tabular"
    TEXT = "text"
    JSON = "json"

    @classmethod
    def of_sql(cls, sql: str) -> "SnowflakeExplainFormat":
        """Read the format back from the ``EXPLAIN`` statement that ran.

        Only this backend's own formatting is expected here: the dialect emits
        either ``EXPLAIN <stmt>``, ``EXPLAIN USING JSON <stmt>`` or ``EXPLAIN
        USING TEXT <stmt>``, with no comment between the keywords. A statement
        that is not an ``EXPLAIN`` at all cannot name a format, so it takes the
        grammar's default (``TABULAR``); a ``USING`` clause naming a format this
        result cannot describe is refused by name instead of guessed at.

        Args:
            sql: The EXPLAIN SQL returned by the dialect.

        Returns:
            The format the statement asked the server for.
        """
        words = cls.leading_words(sql, 3)
        if len(words) < 2 or words[0].upper() != "EXPLAIN" or words[1].upper() != "USING":
            return cls.TABULAR
        if len(words) < 3:
            raise ValueError(
                "the EXPLAIN statement names USING but no format; the result shape cannot be read"
            )
        spelling = words[2].upper()
        if spelling == "TABULAR":
            return cls.TABULAR
        if spelling == "TEXT":
            return cls.TEXT
        if spelling == "JSON":
            return cls.JSON
        raise ValueError(
            "EXPLAIN USING %s is not a format this result describes: Snowflake spells the "
            "plan as TABULAR (the default), TEXT or JSON" % words[2]
        )

    @staticmethod
    def leading_words(sql: str, count: int) -> List[str]:
        """The first *count* whitespace-separated words of *sql*.

        A character scan, not a pattern: the only text read here is the
        canonical prefix this backend writes, and its words are separated by
        single spaces.
        """
        words: List[str] = []
        index = 0
        length = len(sql or "")
        while len(words) < count:
            while index < length and sql[index].isspace():
                index += 1
            if index >= length:
                break
            end = index
            while end < length and not sql[end].isspace():
                end += 1
            words.append(sql[index:end])
            index = end
        return words


class SnowflakeExplainRow(BaseModel):
    """One row of a Snowflake ``EXPLAIN`` result, in either output shape.

    A TABULAR row carries the ten plan columns Snowflake documents:

    * ``step`` -- the plan step number;
    * ``id`` -- the step's identifier in the plan;
    * ``parent_operators`` -- the identifiers of the steps that consume this
      one's output;
    * ``operation`` -- the operator (``TableScan``, ``Filter``, ``Join``, ...);
    * ``objects`` -- the database object the step touches, when it touches one;
    * ``alias`` -- the alias the statement used for that object;
    * ``expressions`` -- the expressions the step evaluates;
    * ``partitions_total`` -- the micro-partitions the object holds;
    * ``partitions_assigned`` -- the micro-partitions the step had to read;
    * ``bytes_assigned`` -- the bytes those partitions hold.

    A TEXT or JSON row carries ``content`` instead, and none of the ten.

    Column spellings
        The documented spelling is what Snowflake names in its output:
        ``parentOperators``, ``partitionsTotal``, ``partitionsAssigned`` and
        ``bytesAssigned`` carry no underscores. This backend's result pipeline
        lower-cases driver column names, so the same row arrives as
        ``parentoperators`` and ``partitionsassigned``. Both are accepted, as
        are the model's own field names. Any other key is refused: a column the
        map does not know means the map is stale, not that the value is
        optional.
    """

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    content: Optional[str] = None
    step: Optional[int] = None
    id: Optional[int] = None
    parent_operators: Optional[str] = Field(
        None, validation_alias=AliasChoices("parentOperators", "parentoperators")
    )
    operation: Optional[str] = None
    objects: Optional[str] = None
    alias: Optional[str] = None
    expressions: Optional[str] = None
    partitions_total: Optional[int] = Field(
        None, validation_alias=AliasChoices("partitionsTotal", "partitionstotal")
    )
    partitions_assigned: Optional[int] = Field(
        None, validation_alias=AliasChoices("partitionsAssigned", "partitionsassigned")
    )
    bytes_assigned: Optional[int] = Field(
        None, validation_alias=AliasChoices("bytesAssigned", "bytesassigned")
    )

    @property
    def is_content_row(self) -> bool:
        """True when this row carries a TEXT/JSON ``content`` cell."""
        return self.content is not None

    @property
    def tabular_columns(self) -> Tuple[str, ...]:
        """The TABULAR columns this row actually carries (non-null only)."""
        carried: Dict[str, Any] = self.model_dump(exclude={"content"}, exclude_none=True)
        return tuple(carried)


class SnowflakeExplainResult(BaseExplainResult):
    """A Snowflake ``EXPLAIN`` result, typed to the shape the server returned.

    Attributes:
        rows: The plan rows, typed by :class:`SnowflakeExplainRow`.
        format: The ``USING`` spelling that produced them; ``TABULAR`` for the
            default and for an explicit ``USING TABULAR``.

    The result keeps ``raw_rows`` and ``sql`` from :class:`BaseExplainResult`,
    so a caller that wants the driver's own dictionaries still has them.

    Planned refusals
        :meth:`create` refuses a row whose columns do not belong to the
        claimed shape -- a ``content`` row in a TABULAR result, a plan column
        in a TEXT/JSON result, or a TEXT/JSON row with no ``content`` -- and a
        row carrying a column spelling the model does not know. The check is
        two-directional because either half can be wrong: the SQL says which
        format was asked for, the rows say which shape came back.

    Index usage
        ``analyze_index_usage`` is deliberately not implemented. Snowflake has
        no secondary indexes, no B-tree, no covering index and no second
        lookup into a row store, so every member of ``IndexUsage`` would be a
        fabricated verdict rather than a reading of the plan. Micro-partition
        pruning is the physical access story here, and it is reported as facts
        (``partitions_total`` vs ``partitions_assigned``, ``bytes_assigned``)
        on each TABULAR scan row; no aggregate is computed because a scan row's
        counters are shared with the plan steps above it.

    A TEXT or JSON plan is one ``content`` cell. :attr:`content` returns it;
    for a TABULAR plan it returns None, because there is no text plan to read.
    """

    rows: List[SnowflakeExplainRow] = Field(default_factory=list)
    format: SnowflakeExplainFormat = SnowflakeExplainFormat.TABULAR

    @classmethod
    def create(
        cls,
        raw_rows: List[Dict[str, Any]],
        sql: str,
        duration: float,
    ) -> "SnowflakeExplainResult":
        """Create the typed result from the rows ``fetch_all()`` returned.

        Args:
            raw_rows: Row dictionaries as the backend's result pipeline
                produced them.
            sql: The EXPLAIN SQL that ran; its ``USING`` clause fixes the
                shape.
            duration: Wall-clock execution time in seconds.

        Returns:
            A result whose rows are validated against the format the SQL named.
        """
        plan_rows = [SnowflakeExplainRow.model_validate(row) for row in raw_rows]
        return cls(
            raw_rows=raw_rows,
            sql=sql,
            duration=duration,
            rows=plan_rows,
            format=SnowflakeExplainFormat.of_sql(sql),
        )

    @model_validator(mode="after")
    def check_rows_match_the_format(self) -> "SnowflakeExplainResult":
        """Refuse a plan whose row shape contradicts the format it was read as."""
        if self.format is SnowflakeExplainFormat.TABULAR:
            if any(row.is_content_row for row in self.rows):
                raise ValueError(
                    "a TABULAR EXPLAIN result carries the plan columns, not a content cell; "
                    "the statement named no USING clause, so the server returned the default "
                    "table shape"
                )
            return self

        if any(row.tabular_columns for row in self.rows):
            raise ValueError(
                "an EXPLAIN USING %s result carries a single content column; a row with plan "
                "columns did not come from the format the statement named"
                % self.format.value.upper()
            )
        if any(row.content is None for row in self.rows):
            raise ValueError(
                "an EXPLAIN USING %s result has one content cell per row; a row with no "
                "content is unreadable" % self.format.value.upper()
            )
        return self

    @property
    def is_tabular(self) -> bool:
        """True when the plan arrived in the default TABULAR shape."""
        return self.format is SnowflakeExplainFormat.TABULAR

    @property
    def content(self) -> Optional[str]:
        """The text plan of a TEXT/JSON result; None for a TABULAR result."""
        for row in self.rows:
            if row.content is not None:
                return row.content
        return None
