# src/rhosocial/activerecord/backend/impl/snowflake/mixins/variant.py
"""SnowflakeVariantMixin — VARIANT semi-structured data type support."""

from typing import Tuple, TYPE_CHECKING
from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError

if TYPE_CHECKING:
    from ..expression.functions.variant import (
        SnowflakeVariantPathAccessExpression,
        SnowflakeVariantCastExpression,
    )


class SnowflakeVariantMixin:
    """Mixin for Snowflake VARIANT semi-structured data type support."""
    __capability_group__ = "variant_type"
    __capability_gate__ = True

    def supports_variant_type(self) -> bool:
        """Snowflake supports VARIANT type."""
        return True

    def validate_variant_type_gate(self) -> bool:
        """One check: this dialect renders the feature. Returns True or raises."""
        if not self.supports_variant_type():
            raise UnsupportedFeatureError(self.name, 'VARIANT')
        return True

    def format_variant_path_access_expression(
        self, expr: "SnowflakeVariantPathAccessExpression"
    ) -> Tuple[str, tuple]:
        """Format VARIANT path access expression using colon notation.

        Args:
            expr: :class:`SnowflakeVariantPathAccessExpression`.

        Returns:
            Tuple of (SQL string, empty params tuple).

        """
        self.validate_variant_type_gate()
        return f'{expr.column}:{expr.path}', ()

    def format_variant_cast_expression(
        self, expr: "SnowflakeVariantCastExpression"
    ) -> Tuple[str, tuple]:
        """Format VARIANT path access with explicit cast.

        Args:
            expr: :class:`SnowflakeVariantCastExpression`.

        Returns:
            Tuple of (SQL string, empty params tuple).

        """
        self.validate_variant_type_gate()
        from rhosocial.activerecord.backend.expression.types import DataType

        target_sql, _ = DataType.as_type(self, expr.target_type).to_sql()
        return f'{expr.column}:{expr.path}::{target_sql}', ()
