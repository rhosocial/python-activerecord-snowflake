# src/rhosocial/activerecord/backend/impl/snowflake/mixins/dql.py
class SnowflakeDQLMixin:
    def supports_having_without_group_by(self) -> bool:
        """Snowflake HAVING is documented as filtering rows produced by GROUP BY.

        The official syntax and usage notes bind HAVING to GROUP BY and do not
        document the implicit-single-group (HAVING without GROUP BY) case, so
        refuse until a real-server confirmation proves the shape is accepted.
        """
        return False
