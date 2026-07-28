"""Add guest-to-Keycloak identity links.

Revision ID: 0002_identity_links
Revises: 0001_baseline
"""

from __future__ import annotations

from alembic import op

revision = "0002_identity_links"
down_revision = "0001_baseline"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        create table if not exists identity_links (
            id text primary key,
            guest_user_id text not null unique,
            keycloak_sub text not null unique,
            linked_at double precision not null
        )
        """
    )


def downgrade() -> None:
    op.execute("drop table if exists identity_links")
