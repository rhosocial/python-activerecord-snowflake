# src/rhosocial/activerecord/backend/impl/snowflake/explain/mixins.py
"""Sync/async EXPLAIN mixins for the Snowflake backend.

The core mixins own the two halves that are not Snowflake's: they create the
``ExplainStatement`` from the dialect and run one ``fetch_all()``. These two
classes own the half that is: they read the rows the server returned into
:class:`SnowflakeExplainResult`.

The tracks stay independent
---------------------------
``SnowflakeExplainBackendMixin`` subclasses ``SyncExplainBackendMixin`` and
awaits nothing; ``AsyncSnowflakeExplainBackendMixin`` subclasses
``AsyncExplainBackendMixin`` and awaits ``fetch_all()``. Neither class holds,
calls or delegates to the other: the async track is not the sync track wrapped
in an executor, and a change to one cannot move the other. What they share is
the parse rule, and that rule lives in the result model
(:meth:`SnowflakeExplainResult.create`), which is not a backend at all.

Both are mixed in *before* the backend's other bases, because
``_ExplainMixinBase`` -- the core mixins' shared base -- defines a default
``_parse_explain_result`` that otherwise wins the MRO and returns the untyped
``BaseExplainResult``.
"""

from typing import Any, Dict, List

from rhosocial.activerecord.backend.explain import (
    AsyncExplainBackendMixin,
    SyncExplainBackendMixin,
)

from .types import SnowflakeExplainResult

__all__ = [
    "AsyncSnowflakeExplainBackendMixin",
    "SnowflakeExplainBackendMixin",
]


class SnowflakeExplainBackendMixin(SyncExplainBackendMixin):
    """Synchronous EXPLAIN for :class:`SnowflakeBackend`.

    ``explain()`` comes from the core mixin and calls ``fetch_all()`` on this
    backend; only the result shape is overridden here.
    """

    def _parse_explain_result(
        self,
        raw_rows: List[Dict[str, Any]],
        sql: str,
        duration: float,
    ) -> SnowflakeExplainResult:
        """Return the typed result for the rows the synchronous path fetched."""
        return SnowflakeExplainResult.create(raw_rows, sql, duration)


class AsyncSnowflakeExplainBackendMixin(AsyncExplainBackendMixin):
    """Asynchronous EXPLAIN for :class:`AsyncSnowflakeBackend`.

    The correlating asynchronous class, not a wrapper around the synchronous
    one: ``explain()`` awaits the backend's own ``fetch_all()``.
    """

    def _parse_explain_result(
        self,
        raw_rows: List[Dict[str, Any]],
        sql: str,
        duration: float,
    ) -> SnowflakeExplainResult:
        """Return the typed result for the rows the asynchronous path fetched."""
        return SnowflakeExplainResult.create(raw_rows, sql, duration)
