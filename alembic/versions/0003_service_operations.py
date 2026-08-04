"""Add service operations intelligence and citizen visit observations.

`service_operations` holds visit-timing guidance per service/district. Rows
seeded from ``config/service_operations.yaml`` carry ``source='synthetic_prior'``
and are progressively replaced by ``service_wait_observations`` reported by
citizens after a real office visit.

Revision ID: 0003_service_operations
Revises: 0002_identity_links
"""

from __future__ import annotations

from alembic import op

revision = "0003_service_operations"
down_revision = "0002_identity_links"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        create table if not exists service_operations (
            id                  text primary key,
            service             text not null,
            district            text,
            office              text,
            avg_office_minutes  double precision,
            p90_office_minutes  double precision,
            processing_days_min double precision,
            processing_days_max double precision,
            typical_trips       int default 1,
            counter_open        text,
            counter_close       text,
            token_cutoff        text,
            best_arrival        text,
            crowd_by_weekday    jsonb,
            seasonality         jsonb,
            online_alternative  jsonb,
            department          text,
            source              text default 'synthetic_prior',
            sample_size         int default 0,
            confidence          text default 'low',
            updated_at          double precision,
            created_at          double precision
        )
        """
    )
    op.execute(
        """
        create unique index if not exists uq_service_operations_scope
            on service_operations(service, coalesce(district, ''), coalesce(office, ''))
        """
    )
    op.execute(
        """
        create table if not exists service_wait_observations (
            id            text primary key,
            user_id       text,
            service       text not null,
            district      text,
            office        text,
            visited_on    text,
            weekday       int,
            arrival_time  text,
            wait_minutes  int,
            trips         int,
            outcome       text,
            source        text default 'citizen_report',
            session_id    text,
            reminder_id   text,
            created_at    double precision
        )
        """
    )
    op.execute(
        "create index if not exists idx_service_ops_service on service_operations(service)"
    )
    op.execute(
        """
        create index if not exists idx_wait_obs_scope
            on service_wait_observations(service, district)
        """
    )


def downgrade() -> None:
    op.execute("drop index if exists idx_wait_obs_scope")
    op.execute("drop index if exists idx_service_ops_service")
    op.execute("drop index if exists uq_service_operations_scope")
    op.execute("drop table if exists service_wait_observations")
    op.execute("drop table if exists service_operations")
