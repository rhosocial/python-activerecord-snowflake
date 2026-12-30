# src/rhosocial/activerecord/backend/impl/snowflake/suggestion/batch_limits_suggestion.py
"""Snowflake's static batch dimensions.

Snowflake documents no numeric ceiling on bind variables per statement. The
ceiling it does document is the size of the SQL text. *Limits on Query Text
Size* (docs.snowflake.com/en/user-guide/query-size-limits) says:

    Snowflake recommends you limit the size of query text (i.e. SQL
    statements) submitted through Snowflake clients to 1 MB per statement.

The same page states that the limit "also applies when binding values in client
applications that use Snowflake connectors and drivers", and that "if data is
batched ... the entire batch must fit within the limit".

That is a byte budget over the statement plus its bound values, not a count of
parameters: how many values fit depends on each value's width, and the
documented figure is a recommendation rather than a hard refusal -- larger
queries process normally, but cannot be rerun or retried because Snowflake
truncates them to 1 MB in the metadata store. No static ``max_parameters`` or
``max_rows`` can be derived from it, and declaring one would silently truncate
a batch of wide values while permitting an equally long batch of narrow ones.

The formatted-length dimension is where that figure *is* answerable, because the
advisory warns rather than refuses -- which is exactly the strength of a
recommendation. ``max_sql_length`` is the documented 1 MB read as one million
characters of SQL text: deliberately the conservative share of a byte budget
that also covers the bound values, and stated as a character count because
this layer sees the formatted text and never the encoded bytes. A caller who
writes a statement above it gets a warning, not a refusal.

The bind-variable rules add no count either. Array binds constrain the *shape*
of an INSERT (only ``INSERT INTO ... VALUES``, with a single-row list of
placeholders) rather than the number of parameters a statement may carry.

The parameter dimensions stay ``None``: the caller's batch size stands and the
framework keeps one statement rather than inventing a number.

Not validated against a live Snowflake account: this environment has none, and
fakesnow does not enforce either documented limit -- it accepts any parameter
count and does not measure statement bytes -- so only this declaration and its
arithmetic are tested.
"""

from rhosocial.activerecord.backend.suggestion import (
    BatchLimitProperty,
    BatchLimitStrategy,
    BatchLimitsRequest,
    BatchLimitsSuggestion,
    SuggestionAnswerStatus,
    SuggestionValueState,
    suggestion_property_reports,
)

#: The documented one-megabyte recommendation, read as SQL characters.
SNOWFLAKE_MAX_SQL_LENGTH = 1_000_000

#: One immutable default: the request is frozen, so sharing it is safe.
_DEFAULT_BATCH_LIMITS_REQUEST = BatchLimitsRequest()


class SnowflakeBatchLimitsSuggestionMixin:
    """Answer the batch dimensions one Snowflake statement has."""

    def suggest_batch_limits(
        self, request: BatchLimitsRequest = _DEFAULT_BATCH_LIMITS_REQUEST
    ) -> BatchLimitsSuggestion:
        """State no parameter limit; the length dimension carries 1 MB."""
        limit = SNOWFLAKE_MAX_SQL_LENGTH
        requested = [property_.value for property_ in request.requested]
        reasons = {
            BatchLimitProperty.MAX_ROWS.value: ("Snowflake documents no static row-count limit"),
            BatchLimitProperty.MAX_PARAMETERS.value: (
                "Snowflake documents no static bind-parameter count"
            ),
            BatchLimitProperty.DEFAULT_ROWS.value: ("Snowflake suggests no default batch size"),
        }
        if request.sql_length is not None and request.sql_length > limit:
            reason = (
                f"a {request.sql_length}-character statement exceeds "
                f"Snowflake's {limit}-character recommended query text size"
            )
            reasons[BatchLimitProperty.MAX_SQL_LENGTH.value] = reason
            return BatchLimitsSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                alternatives=(BatchLimitStrategy.SMALLER_BATCH,),
                reason=reason,
                property_reports=suggestion_property_reports(requested, (), reasons),
            )
        honoured = [BatchLimitProperty.MAX_SQL_LENGTH.value]
        if request.row_count is not None:
            rows_per_statement = request.row_count
            honoured.append(BatchLimitProperty.ROWS_PER_STATEMENT.value)
        else:
            rows_per_statement = None
            reasons[BatchLimitProperty.ROWS_PER_STATEMENT.value] = (
                "no planned row count was supplied"
            )
        return BatchLimitsSuggestion(
            max_sql_length=limit,
            rows_per_statement=rows_per_statement,
            property_reports=suggestion_property_reports(requested, honoured, reasons),
        )


__all__ = ["SnowflakeBatchLimitsSuggestionMixin"]
