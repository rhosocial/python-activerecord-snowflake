# src/rhosocial/activerecord/backend/impl/snowflake/mixins/collation.py
"""Snowflake collation support mixin."""
from typing import Tuple, TYPE_CHECKING

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError

if TYPE_CHECKING:
    from rhosocial.activerecord.backend.expression.functions import CollateFunction
    from rhosocial.activerecord.backend.expression.statements import CollationClause


class SnowflakeCollationMixin:
    """Snowflake COLLATE expression support."""
    # Ungated: each member names its own independent probe (or is only a spelling).
    __capability_gate__ = False

    def supports_collate_expression(self) -> bool:
        """Snowflake supports expression-level COLLATE."""
        return True

    def validate_collation_name(self, expr: "CollateFunction") -> bool:
        """One check: refuse schema-qualified specs and unknown collations."""
        # A schema-qualified collation is the one option the core node still
        # carries; Snowflake's collation specs are spec strings like 'en-ci'
        # and are never schema-qualified, so the option is refused rather than
        # formatted. Core replaced the former open ``**collation_options`` bag
        # with this named parameter, so the refusal names it directly.
        if expr.schema:
            raise UnsupportedFeatureError(self.name, "COLLATE options: schema")
        from ..collation import validate_snowflake_collation_name
        validate_snowflake_collation_name(expr.collation_name, self.version_or_none)
        return True

    def format_collation_name(self, expr: "CollateFunction") -> str:
        """Spell the validated Snowflake collation spec as a quoted string."""
        from ..collation import validate_snowflake_collation_name
        spec = validate_snowflake_collation_name(expr.collation_name, self.version_or_none)
        return f"'{self.escape_sql_string(spec)}'"

    def format_collation_clause(self, expr: "CollationClause") -> Tuple[str, tuple]:
        """Snowflake requires a quoted collation specification on a column.

        The deriver hands over an expression-layer ``CollationClause``; the
        spec is validated against this dialect's catalogue and spelled as a
        quoted string literal, the only form Snowflake accepts.
        """
        from ..collation import validate_snowflake_collation_name

        spec = validate_snowflake_collation_name(expr.name, self.version_or_none)
        return f" COLLATE '{self.escape_sql_string(spec)}'", ()


__all__ = ['SnowflakeCollationMixin']
