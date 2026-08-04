"""Keep the original prior so repeated posterior recomputes stay anchored.

Without this column the blend would fold each new observation into the previous
posterior instead of into the untouched prior, so the estimate would drift
further every time the worker recomputed it rather than converging.

Revision ID: 0006_operations_prior_anchor
Revises: 0005_session_meta
"""

from __future__ import annotations

from alembic import op

revision = "0006_operations_prior_anchor"
down_revision = "0005_session_meta"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "alter table service_operations "
        "add column if not exists prior_office_minutes double precision"
    )


def downgrade() -> None:
    op.execute("alter table service_operations drop column if exists prior_office_minutes")
