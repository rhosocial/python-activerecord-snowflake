# src/rhosocial/activerecord/backend/impl/snowflake/suggestion/dml_returning_suggestion.py
"""Snowflake's answer to ``suggest_dml_returning``.

Snowflake has no DML-level ``RETURNING`` clause.  Its nearest mechanism --
``LAST_QUERY_ID()`` followed by ``RESULT_SCAN`` -- cannot stand in for one: an
``INSERT`` only leaves the number of inserted rows behind, not the row itself,
so any generated key is already out of reach by the time the statement returns.

The honest answer is a follow-up read for INSERT and UPDATE:

* INSERT and UPDATE read the row *after* the write, by a key the caller holds
  (primary or natural) or by the write predicate.  The write holds its row
  locks until commit, so no read lock is needed.

Every follow-up joins the same explicit transaction as the write.  Snowflake is
READ COMMITTED, and a transaction sees its own writes, so the read must share
that transaction rather than merely the session.

DELETE gets no follow-up at all.  Its row would only be capturable by a read
*before* the write, and Snowflake offers neither a read lock (SELECT takes no
row lock) nor a stronger isolation than READ COMMITTED; another transaction can
change the row between the read and the delete, so the pre-read cannot promise
it captured the row the delete removes.

An INSERT whose only key is database-generated, and that gets neither a caller
key nor a natural key, is writable but has no way to hand the new row back.

This module states the policy only and never renders SQL or queries the database.
"""

from __future__ import annotations

from typing import Optional

from rhosocial.activerecord.backend.suggestion.definitions import (
    DMLOperation,
    DMLReturningRequest,
    DMLReturningSuggestion,
    FollowUpKeySource,
    FollowUpLock,
    FollowUpTiming,
    ObjectKind,
    ReturningColumns,
    ReturningConsistency,
    ReturningMechanism,
    ReturningResult,
    ReturningScope,
    ReturningValueType,
    follow_up_read,
    suggestion_property_reports,
)

#: Every request attribute this answer reports on.
_REQUESTED = (
    "object_kind",
    "primary_key",
    "natural_key",
    "caller_key",
    "bulk",
    "operation",
)

#: The five facts every table answer reads; only ``bulk`` can stay unhonoured.
_TABLE_FACTS = ("object_kind", "primary_key", "natural_key", "caller_key", "operation")

_VIEW_REASON = "a view is not a writable object, so no DML return policy applies"

_NO_RETURN_REASON = (
    "Snowflake has no RETURNING clause, and LAST_QUERY_ID()/RESULT_SCAN only "
    "reports the inserted row count; a database-generated key cannot be "
    "recovered after the write"
)

_BATCH_REASON = (
    "Snowflake exposes no statement that returns a batch of written rows; the "
    "follow-up reads one row at a time"
)

_DELETE_REASON = (
    "a deleted row is only capturable by a read before the DELETE, and "
    "Snowflake's SELECT takes no row lock while READ COMMITTED offers no "
    "stronger isolation, so another transaction can change the row between the "
    "read and the delete; the pre-read cannot promise it captured the row the "
    "delete removes"
)

_DELETE_ALTERNATIVES = (
    "read the row before the DELETE and accept that only the caller's own "
    "concurrency control can keep it stable",
    "copy the row into a caller-owned table inside the same transaction before the DELETE",
)


def _reports(*, bulk: bool) -> tuple:
    """Report the six request facts, explaining the one a batch cannot have."""
    honoured = tuple(_TABLE_FACTS)
    reasons = {}
    if bulk:
        reasons["bulk"] = _BATCH_REASON
    else:
        honoured = honoured + ("bulk",)
    return suggestion_property_reports(_REQUESTED, honoured, reasons)


_NOT_WRITABLE = DMLReturningSuggestion(
    writable=False,
    mechanism=ReturningMechanism.NONE,
    result=ReturningResult.NONE,
    columns=ReturningColumns.NONE,
    value_type=ReturningValueType.NONE,
    scope=ReturningScope.NONE,
    consistency=ReturningConsistency.NONE,
    reason=_VIEW_REASON,
    property_reports=suggestion_property_reports(
        _REQUESTED, ("object_kind",), {name: _VIEW_REASON for name in _REQUESTED}
    ),
)


def _no_return(request: DMLReturningRequest) -> DMLReturningSuggestion:
    """A writable table with no key that identifies the written row."""
    return DMLReturningSuggestion(
        writable=True,
        mechanism=ReturningMechanism.NONE,
        result=ReturningResult.NONE,
        columns=ReturningColumns.NONE,
        value_type=ReturningValueType.NONE,
        scope=ReturningScope.NONE,
        consistency=ReturningConsistency.NONE,
        alternatives=("supply a caller key", "declare a natural key"),
        reason=_NO_RETURN_REASON,
        property_reports=_reports(bulk=request.bulk),
    )


def _delete_no_return(request: DMLReturningRequest) -> DMLReturningSuggestion:
    """A DELETE cannot hand its row back: no stable read exists for it."""
    return DMLReturningSuggestion(
        writable=True,
        mechanism=ReturningMechanism.NONE,
        result=ReturningResult.NONE,
        columns=ReturningColumns.NONE,
        value_type=ReturningValueType.NONE,
        scope=ReturningScope.NONE,
        consistency=ReturningConsistency.NONE,
        alternatives=_DELETE_ALTERNATIVES,
        reason=_DELETE_REASON,
        property_reports=_reports(bulk=request.bulk),
    )


def _follow_up_plan(
    request: DMLReturningRequest,
    key_source: FollowUpKeySource,
    *,
    timing: FollowUpTiming,
) -> DMLReturningSuggestion:
    """Build a single-row follow-up that shares the write's transaction.

    Snowflake does not let another session see an uncommitted write, so the
    read has to join the same explicit transaction.  The write holds its row
    locks until commit and the read follows it, so the read takes no lock.
    """
    consistency = ReturningConsistency.SAME_TRANSACTION
    return DMLReturningSuggestion(
        writable=True,
        mechanism=ReturningMechanism.FOLLOW_UP,
        result=ReturningResult.ROW,
        columns=ReturningColumns.ANY,
        value_type=ReturningValueType.ANY,
        scope=ReturningScope.SINGLE,
        consistency=consistency,
        follow_up=follow_up_read(
            key_source,
            timing=timing,
            consistency=consistency,
            lock=FollowUpLock.NONE,
        ),
        property_reports=_reports(bulk=request.bulk),
    )


def _insert_follow_up_key(
    request: DMLReturningRequest,
) -> Optional[FollowUpKeySource]:
    """Which key an INSERT read-back can use, if any.

    A primary key only identifies the new row when the caller supplies its
    value; a database-generated key is out of reach.
    """
    if request.caller_key:
        return FollowUpKeySource.PRIMARY_KEY
    if request.natural_key:
        return FollowUpKeySource.NATURAL_KEY
    return None


class SnowflakeDMLReturningSuggestionMixin:
    """How a Snowflake write hands the affected row back.

    Deliberately a plain class, like the other Snowflake suggestion mixins: the
    dialect satisfies ``DMLReturningSuggestionSupport`` structurally, so no
    protocol subclass intercepts the dialect's ``super().__init__()`` chain.

    ``bulk`` does not change the answer.  A follow-up read is scoped to one row
    (``scope=SINGLE``); Snowflake exposes no statement that returns a batch of
    written rows, so a bulk caller has to fall back to per-row writes or refuse
    the batch.  Reporting ``FOLLOW_UP`` still tells it which mechanism exists,
    while the scope says how far that mechanism reaches.
    """

    def suggest_dml_returning(self, request: DMLReturningRequest) -> DMLReturningSuggestion:
        """Answer how the caller obtains the written row or its generated key."""
        if request.object_kind is ObjectKind.VIEW:
            return _NOT_WRITABLE

        if request.operation is DMLOperation.INSERT:
            key_source = _insert_follow_up_key(request)
            if key_source is not None:
                return _follow_up_plan(request, key_source, timing=FollowUpTiming.AFTER_WRITE)
            # Writable, but no key identifies the row.  A database-generated
            # key cannot be recovered, and LAST_QUERY_ID()/RESULT_SCAN would
            # only show the inserted row count.
            return _no_return(request)

        if request.operation is DMLOperation.UPDATE:
            key_source = (
                FollowUpKeySource.PRIMARY_KEY
                if request.caller_key
                else FollowUpKeySource.WRITE_PREDICATE
            )
            return _follow_up_plan(request, key_source, timing=FollowUpTiming.AFTER_WRITE)

        # DELETE: only a pre-read could capture the row, and Snowflake cannot
        # make that pre-read stable (SELECT takes no lock; READ COMMITTED).
        return _delete_no_return(request)


__all__ = ["SnowflakeDMLReturningSuggestionMixin"]
