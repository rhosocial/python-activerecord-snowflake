# src/rhosocial/activerecord/backend/impl/snowflake/mixins/task.py
"""SnowflakeTaskMixin — task (scheduled SQL) DDL support."""

from typing import Tuple, TYPE_CHECKING

from ..expression.statements.ddl.task import SnowflakeAlterTaskMode
from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError

if TYPE_CHECKING:
    from ..expression.statements.ddl.task import (
        SnowflakeAlterTaskStatement,
        SnowflakeCreateTaskStatement,
        SnowflakeDropTaskStatement,
        SnowflakeExecuteTaskStatement,
    )


class SnowflakeTaskMixin:
    """Mixin for Snowflake task (scheduler) support."""
    __capability_group__ = "tasks"
    __capability_gate__ = True

    def supports_tasks(self) -> bool:
        """Snowflake supports tasks."""
        return True

    def validate_tasks_gate(self) -> bool:
        """One check: this dialect renders the feature. Returns True or raises."""
        if not self.supports_tasks():
            raise UnsupportedFeatureError(self.name, 'TASK')
        return True

    def format_create_task_statement(
        self, expr: "SnowflakeCreateTaskStatement"
    ) -> Tuple[str, tuple]:
        """Format CREATE [OR REPLACE] TASK statement.

        Args:
            expr: :class:`SnowflakeCreateTaskStatement`.

        Returns:
            Tuple of (SQL string, empty params tuple).

        """
        self.validate_tasks_gate()
        parts = ["CREATE"]
        if expr.or_replace:
            parts.append("OR REPLACE")
        parts.append("TASK")
        if expr.if_not_exists:
            parts.append("IF NOT EXISTS")
        parts.append(self.format_identifier(expr.name))
        if expr.warehouse is not None:
            parts.append(
                f"WAREHOUSE = {self.format_identifier(expr.warehouse)}"
            )
        if expr.user_task_managed_initial_warehouse_size is not None:
            parts.append(
                "USER_TASK_MANAGED_INITIAL_WAREHOUSE_SIZE = "
                f"{self.format_identifier(expr.user_task_managed_initial_warehouse_size)}"
            )
        schedule = None
        if expr.using_cron is not None:
            cron = f"USING CRON {expr.using_cron}"
            if expr.timezone is not None:
                cron += f" {self.escape_sql_string(str(expr.timezone))}"
            schedule = f"SCHEDULE = '{cron}'"
        elif expr.schedule is not None:
            value = self.escape_sql_string(str(expr.schedule))
            schedule = f"SCHEDULE = '{value}'"
        if schedule:
            parts.append(schedule)
        if expr.allow_overlapping_execution is not None:
            parts.append(
                "ALLOW_OVERLAPPING_EXECUTION = "
                f"{str(bool(expr.allow_overlapping_execution)).upper()}"
            )
        if expr.comment is not None:
            parts.append(
                f"COMMENT = '{self.escape_sql_string(expr.comment)}'"
            )
        if expr.after:
            after = ", ".join(self.format_identifier(t) for t in expr.after)
            parts.append(f"AFTER {after}")
        if expr.when is not None:
            parts.append(f"WHEN {expr.when}")
        if expr.sql is not None:
            parts.extend(["AS", str(expr.sql)])
        return " ".join(parts), ()

    def format_alter_task_statement(
        self, expr: "SnowflakeAlterTaskStatement"
    ) -> Tuple[str, tuple]:
        """Format ALTER TASK statement.

        Emits ``RESUME`` / ``SUSPEND`` / ``ADD AFTER`` / ``REMOVE AFTER`` /
        ``SET ...`` based on :attr:`expr.mode`.

        Args:
            expr: :class:`SnowflakeAlterTaskStatement`.

        Returns:
            Tuple of (SQL string, empty params tuple).

        Raises:
            ValueError: ADD/REMOVE AFTER without ``after``, or SET with
                no property.
        """
        self.validate_tasks_gate()
        parts = ["ALTER TASK"]
        if expr.if_exists:
            parts.append("IF EXISTS")
        parts.append(self.format_identifier(expr.name))
        mode = expr.mode
        if mode is SnowflakeAlterTaskMode.RESUME:
            parts.append("RESUME")
            return " ".join(parts), ()
        if mode is SnowflakeAlterTaskMode.SUSPEND:
            parts.append("SUSPEND")
            return " ".join(parts), ()
        if mode is SnowflakeAlterTaskMode.ADD_AFTER:
            if not expr.after:
                raise ValueError("ALTER TASK ADD AFTER requires tasks")
            after = ", ".join(self.format_identifier(t) for t in expr.after)
            parts.append(f"ADD AFTER {after}")
            return " ".join(parts), ()
        if mode is SnowflakeAlterTaskMode.REMOVE_AFTER:
            if not expr.after:
                raise ValueError("ALTER TASK REMOVE AFTER requires tasks")
            after = ", ".join(self.format_identifier(t) for t in expr.after)
            parts.append(f"REMOVE AFTER {after}")
            return " ".join(parts), ()
        options = []
        if expr.warehouse is not None:
            options.append(
                f"WAREHOUSE = {self.format_identifier(expr.warehouse)}"
            )
        schedule = None
        if expr.using_cron is not None:
            cron = f"USING CRON {expr.using_cron}"
            if expr.timezone is not None:
                cron += f" {self.escape_sql_string(str(expr.timezone))}"
            schedule = f"SCHEDULE = '{cron}'"
        elif expr.schedule is not None:
            value = self.escape_sql_string(str(expr.schedule))
            schedule = f"SCHEDULE = '{value}'"
        if schedule:
            options.append(schedule)
        if not options:
            raise ValueError("ALTER TASK SET requires at least one property")
        parts.append("SET")
        parts.extend(options)
        return " ".join(parts), ()

    def format_execute_task_statement(
        self, expr: "SnowflakeExecuteTaskStatement"
    ) -> Tuple[str, tuple]:
        """Format EXECUTE TASK statement.

        Args:
            expr: :class:`SnowflakeExecuteTaskStatement`.

        Returns:
            Tuple of (SQL string, empty params tuple).

        """
        self.validate_tasks_gate()
        parts = ["EXECUTE TASK", self.format_identifier(expr.name)]
        if expr.retry_last:
            parts.append("RETRY LAST")
        return " ".join(parts), ()

    def format_drop_task_statement(
        self, expr: "SnowflakeDropTaskStatement"
    ) -> Tuple[str, tuple]:
        """Format DROP TASK statement.

        Args:
            expr: :class:`SnowflakeDropTaskStatement`.

        Returns:
            Tuple of (SQL string, empty params tuple).

        """
        self.validate_tasks_gate()
        parts = ["DROP TASK"]
        if expr.if_exists:
            parts.append("IF EXISTS")
        parts.append(self.format_identifier(expr.name))
        return " ".join(parts), ()
