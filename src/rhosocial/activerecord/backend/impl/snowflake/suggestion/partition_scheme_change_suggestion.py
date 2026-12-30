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
turned into a fabricated create/drop/alter chain: a real change is refused with
the clustering route named, while an unchanged declaration is a plain
``satisfied/absent`` answer -- no change is not a refusal.

Evidence: https://docs.snowflake.com/en/user-guide/tables-clustering-micropartitions
and the ``partition_capability()`` / ``supports_table_partitioning()`` probes
in :mod:`..partition`.
"""

from rhosocial.activerecord.backend.suggestion.definitions import (
    ChangePointFallback,
    PartitionSchemeChangeRequest,
    PartitionSchemeChangeSuggestion,
    SuggestionAnswerStatus,
    SuggestionValueState,
)
from rhosocial.activerecord.backend.suggestion.definitions.change_plan import (
    change_point_reports,
)

#: One immutable default: the request is frozen, so sharing it is safe.
_DEFAULT_PARTITION_SCHEME_CHANGE_REQUEST = PartitionSchemeChangeRequest()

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
        self,
        request: PartitionSchemeChangeRequest = _DEFAULT_PARTITION_SCHEME_CHANGE_REQUEST,
    ) -> PartitionSchemeChangeSuggestion:
        """Refuse a real scheme change; answer an unchanged one as no change."""
        unchanged = (
            request.old_partition == request.new_partition
            and request.old_partition_declaration == request.new_partition_declaration
        )
        if unchanged:
            return PartitionSchemeChangeSuggestion(
                SuggestionAnswerStatus.SATISFIED,
                SuggestionValueState.ABSENT,
                reason="the partitioning scheme did not change",
                property_reports=change_point_reports(request.requested, request.requested),
            )
        return PartitionSchemeChangeSuggestion(
            SuggestionAnswerStatus.REFUSED,
            SuggestionValueState.ABSENT,
            alternatives=_ALTERNATIVES,
            reason=_REASON,
            property_reports=change_point_reports(
                request.requested, (), {item: _REASON for item in request.requested}
            ),
        )


__all__ = ["SnowflakePartitionSchemeChangeSuggestionMixin"]
