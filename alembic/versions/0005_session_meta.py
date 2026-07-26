"""Give chat sessions a metadata bag for conversation slots.

Follow-up answers ("this is a renewal", "I'm in Kandy") are session state, not
durable memory, so they live here rather than in mem_facts unless the citizen
has memory enabled and the slot describes the person rather than the errand.

Revision ID: 0005_session_meta
Revises: 0004_task_hierarchy
"""

from __future__ import annotations

from alembic import op

revision = "0005_session_meta"
down_revision = "0004_task_hierarchy"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("alter table chat_sessions add column if not exists meta jsonb")


def downgrade() -> None:
    op.execute("alter table chat_sessions drop column if exists meta")
