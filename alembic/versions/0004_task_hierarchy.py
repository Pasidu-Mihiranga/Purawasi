"""Give citizen tasks a two-level hierarchy.

Before this revision every checklist item became a flat, unrelated task row, so
a citizen pursuing two services saw one undifferentiated list with no progress
and no grouping. A task now either *is* a service track (``parent_task_id`` is
null, ``kind='service_track'``) or belongs to one.

Existing rows are backfilled as standalone ``document`` tasks, which keeps the
legacy flat behaviour working untouched.

Revision ID: 0004_task_hierarchy
Revises: 0003_service_operations
"""

from __future__ import annotations

from alembic import op

revision = "0004_task_hierarchy"
down_revision = "0003_service_operations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("alter table citizen_tasks add column if not exists parent_task_id text")
    op.execute("alter table citizen_tasks add column if not exists kind text default 'document'")
    op.execute("alter table citizen_tasks add column if not exists prerequisite_of text")
    op.execute("alter table citizen_tasks add column if not exists target_date double precision")
    op.execute("alter table citizen_tasks add column if not exists lead_time_days int")
    op.execute("alter table citizen_tasks add column if not exists position int default 0")
    # Backfill pre-hierarchy rows so `kind` is never null for existing citizens.
    op.execute("update citizen_tasks set kind = 'document' where kind is null")
    op.execute(
        """
        create index if not exists idx_tasks_parent
            on citizen_tasks(parent_task_id, status)
        """
    )
    op.execute(
        """
        create index if not exists idx_tasks_user_kind
            on citizen_tasks(user_id, kind, status)
        """
    )


def downgrade() -> None:
    op.execute("drop index if exists idx_tasks_user_kind")
    op.execute("drop index if exists idx_tasks_parent")
    for column in ("position", "lead_time_days", "target_date",
                   "prerequisite_of", "kind", "parent_task_id"):
        op.execute(f"alter table citizen_tasks drop column if exists {column}")
