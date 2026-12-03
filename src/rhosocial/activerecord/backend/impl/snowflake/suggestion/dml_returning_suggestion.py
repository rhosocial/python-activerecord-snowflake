# src/rhosocial/activerecord/backend/impl/snowflake/suggestion/dml_returning_suggestion.py
"""Snowflake's answer to ``suggest_dml_returning``.

Snowflake has no DML-level ``RETURNING`` clause.  Its nearest mechanism --
``LAST_QUERY_ID()`` followed by ``RESULT_SCAN`` -- cannot stand in for one: an
``INSERT`` only leaves the number of inserted rows behind, not the row itself,
so any generated key is already out of reach by the time the statement returns.
The suggestion therefore offers only the two honest routes:

* a caller that holds a unique key (natural or caller-supplied) writes and then
  reads the row back in the same explicit transaction;
* a table whose only key is database-generated, with no key the caller can
  supply, is writable but has no way to hand the new row back.

The two INSERT forms are the backend's concern; this module states the policy
only and never renders SQL or queries the database.
"""

from __future__ import annotations

from rhosocial.activerecord.backend.suggestion.definitions import (
    DMLReturningRequest,
    DMLReturningSuggestion,
    ObjectKind,
    ReturningColumns,
    ReturningConsistency,
    ReturningMechanism,
    ReturningResult,
    ReturningScope,
    ReturningValueType,
)


class SnowflakeDMLReturningSuggestionMixin:
    """How a Snowflake INSERT hands the new record back.

    Deliberately a plain class, like the other Snowflake suggestion mixins: the
    dialect satisfies ``DMLReturningSuggestionSupport`` structurally, so no
    protocol subclass intercepts the dialect's ``super().__init__()`` chain.

    ``bulk`` does not change the answer.  A follow-up read is scoped to one row
    (``scope=SINGLE``); Snowflake exposes no statement that returns a batch of
    written rows, so a bulk caller has to fall back to per-row writes or refuse
    the batch.  Reporting ``FOLLOW_UP`` still tells it which mechanism exists,
    while the scope says how far that mechanism reaches.
    """

    def suggest_dml_returning(
        self, request: DMLReturningRequest
    ) -> DMLReturningSuggestion:
        """Answer how the caller obtains the new record or its generated key."""
        if request.object_kind is ObjectKind.VIEW:
            return DMLReturningSuggestion(
                writable=False,
                mechanism=ReturningMechanism.NONE,
                result=ReturningResult.NONE,
                columns=ReturningColumns.NONE,
                value_type=ReturningValueType.NONE,
                scope=ReturningScope.NONE,
                consistency=ReturningConsistency.NONE,
            )

        if request.natural_key or request.caller_key:
            # The write and the read-back share one explicit transaction.
            # Snowflake is READ COMMITTED, and a transaction sees its own
            # writes, so the follow-up read must join that transaction rather
            # than merely the session.
            return DMLReturningSuggestion(
                writable=True,
                mechanism=ReturningMechanism.FOLLOW_UP,
                result=ReturningResult.ROW,
                columns=ReturningColumns.ANY,
                value_type=ReturningValueType.ANY,
                scope=ReturningScope.SINGLE,
                consistency=ReturningConsistency.SAME_TRANSACTION,
            )

        # Writable, but no key identifies the row.  A database-generated key
        # cannot be recovered, and LAST_QUERY_ID()/RESULT_SCAN would only show
        # the inserted row count.
        return DMLReturningSuggestion(
            writable=True,
            mechanism=ReturningMechanism.NONE,
            result=ReturningResult.NONE,
            columns=ReturningColumns.NONE,
            value_type=ReturningValueType.NONE,
            scope=ReturningScope.NONE,
            consistency=ReturningConsistency.NONE,
        )


__all__ = ["SnowflakeDMLReturningSuggestionMixin"]
