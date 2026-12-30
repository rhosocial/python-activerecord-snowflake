# src/rhosocial/activerecord/backend/impl/snowflake/mixins/set_operation.py
"""Snowflake set-operation capabilities and word mapping.

Snowflake spells all four operations the SQL-standard way, so this mixin adds
no spelling *override* -- it answers the shared hook's default through
:meth:`set_operation_keyword` anyway, which is what makes the binary
``SetOperation`` and the ``SetOperationStatement`` agree by construction rather
than by two coincidentally-equal format strings.

Result-level ``ORDER BY`` / ``LIMIT`` are advertised: Snowflake applies a clause
written after the last branch to the combined result. A locking clause is not a
compound-query clause (Snowflake has no ``FOR UPDATE`` at all), so
``supports_set_operation_for_update`` answers False and a locked arm is refused
by name. Parenthesised arms are left at the conservative default: the dialect
does not declare the grouping form, so an arm carrying its own trailing clause is
refused rather than formatted as ``(SELECT ...) UNION ...``.
"""

from typing import TYPE_CHECKING

if TYPE_CHECKING:  # pragma: no cover
    from rhosocial.activerecord.backend.expression.sources.query_sources import (
        SetOperationKind,
    )

#: Snowflake spells every operation with the SQL-standard word. The table is
#: explicit rather than an implicit fall-through to the core one so the answer
#: is readable from this package alone.
_OP_SPELLINGS = {
    "union": "UNION",
    "union_all": "UNION ALL",
    "intersect": "INTERSECT",
    "except": "EXCEPT",
}


class SnowflakeSetOperationMixin:
    """Snowflake set operation support.

    Snowflake supports UNION, UNION ALL, INTERSECT, EXCEPT, plus ORDER BY and
    LIMIT/OFFSET over the combined result.
    """

    # Ungated: each member names its own independent probe (or is only a spelling).
    __capability_gate__ = False

    def supports_union(self) -> bool:
        """Snowflake supports UNION."""
        return True

    def supports_union_all(self) -> bool:
        """Snowflake supports UNION ALL."""
        return True

    def supports_intersect(self) -> bool:
        """Snowflake supports INTERSECT."""
        return True

    def supports_except(self) -> bool:
        """Snowflake supports EXCEPT/MINUS."""
        return True

    def supports_set_operation_order_by(self) -> bool:
        """A trailing ORDER BY applies to the whole compound result."""
        return True

    def supports_set_operation_limit_offset(self) -> bool:
        """A trailing LIMIT/OFFSET applies to the whole compound result."""
        return True

    def supports_set_operation_for_update(self) -> bool:
        """Snowflake has no row-locking clause to place on a compound."""
        return False

    def set_operation_keyword(self, op: "SetOperationKind") -> str:
        """The word Snowflake writes for *op*.

        Args:
            op: The operation word the node carries.

        Returns:
            The SQL-standard spelling of the operator.
        """
        return _OP_SPELLINGS[str(op)]


__all__ = ['SnowflakeSetOperationMixin']
