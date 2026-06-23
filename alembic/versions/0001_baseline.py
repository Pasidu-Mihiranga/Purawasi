"""Baseline schema — adopt the existing sql/schema.sql.

This makes the current hand-applied schema the versioned starting point. Future
schema changes must be added as new Alembic revisions rather than edited into
schema.sql by hand.

Revision ID: 0001_baseline
Revises:
Create Date: 2026-06-23
"""

from __future__ import annotations

from pathlib import Path

from alembic import op

revision = "0001_baseline"
down_revision = None
branch_labels = None
depends_on = None

_SCHEMA = Path(__file__).resolve().parents[2] / "sql" / "schema.sql"


def upgrade() -> None:
    sql = _SCHEMA.read_text()
    # schema.sql is written to be idempotent (CREATE TABLE IF NOT EXISTS), so this
    # baseline can be applied on top of an already-provisioned database.
    op.execute(sql)


def downgrade() -> None:
    # No destructive downgrade for the baseline — dropping all government/citizen
    # tables here would be dangerous. Restore from backup instead.
    raise NotImplementedError("Baseline migration cannot be downgraded.")
