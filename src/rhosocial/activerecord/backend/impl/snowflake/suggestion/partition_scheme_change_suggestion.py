# src/rhosocial/activerecord/backend/impl/snowflake/suggestion/partition_scheme_change_suggestion.py
"""Snowflake's partition-scheme-change suggestion.

Snowflake's ``partition_capability()`` is ``AUTOMATIC``: standard tables are
divided into micro-partitions by the engine, with no user-addressable
partition names, ids or boundaries. ``CLUSTER BY`` controls *clustering* --
which micro-partitions hold which values -- and is a clustering action in
``ALTER TABLE``, not partition DDL. ``supports_table_partitioning()`` is
``False`` because no declarative (RANGE/LIST/HASH) partitioning exists; the
eight partition-lifecycle suggestions all answer ``False`` for the same
reason.

A change between two partition declarations therefore has no DDL statement to
suggest, automatic or otherwise. The ``AUTOMATIC`` capability must never be
turned into a fabricated build/drop/alter chain: the explicit ``False`` state
is returned, with the engine-managed reason recorded here.

Evidence: https://docs.snowflake.com/en/user-guide/tables-clustering-micropartitions
and the ``partition_capability()`` / ``supports_table_partitioning()`` probes
in :mod:`..partition`.
"""

from dataclasses import replace

from rhosocial.activerecord.backend.suggestion.definitions import (
    ChangePointFallback,
    PartitionSchemeChangeSuggestion,
    suggestion_property_reports,
)

#: The point fields this answer reads to describe the refused request.
_REQUESTED = (
    "table_name",
    "old_partition_declaration",
    "new_partition_declaration",
)

#: The mechanism kind of the route that remains; the wording stays in ``reason``.
_ALTERNATIVES = (ChangePointFallback.OTHER_CLAUSE,)

_REASON = (
    "Snowflake partitions tables automatically into micro-partitions; "
    "CLUSTER BY changes clustering, not the partition scheme, so no partition "
    "DDL exists to apply this declaration; use CLUSTER BY to co-locate rows "
    "by these columns"
)


class SnowflakePartitionSchemeChangeSuggestionMixin:
    """Answer the partition-scheme-change decision point as unsupported."""

    def suggest_partition_scheme_change(
        self, point: PartitionSchemeChangeSuggestion
    ) -> PartitionSchemeChangeSuggestion:
        """Return ``point`` with ``operations=False`` (unaddressable).

        The refusal names the engine-managed reason and the clustering route
        that remains available, and reports the fields it read.
        """
        reports = suggestion_property_reports(
            _REQUESTED, (), {name: _REASON for name in _REQUESTED}
        )
        return replace(
            point,
            operations=False,
            alternatives=_ALTERNATIVES,
            reason=_REASON,
            property_reports=reports,
        )


__all__ = ["SnowflakePartitionSchemeChangeSuggestionMixin"]
