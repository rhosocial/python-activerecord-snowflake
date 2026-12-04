# tests/rhosocial/activerecord_snowflake_test/feature/basic/dml/test_deleted_snapshot.py
"""Delete snapshots need a stable pre-read, which Snowflake cannot provide.

ActiveRecord produces the snapshot by reading the full row before the DELETE
inside one transaction. Snowflake only provides READ COMMITTED and a ``SELECT``
takes no row lock, so another transaction can change the row between the read
and the delete. The dialect therefore answers ``NONE`` for the delete read-back
and the write path refuses ``keep_snapshot=True``. The shared contract cannot
hold here, so it is skipped as a whole rather than weakened test by test.
"""

import pytest
from rhosocial.activerecord.testsuite.feature.basic.dml.test_deleted_snapshot import *  # noqa: F401,F403

pytestmark = pytest.mark.skip(
    reason=(
        "Snowflake only provides READ COMMITTED and SELECT takes no row lock; "
        "a delete snapshot needs a stable pre-read"
    )
)
