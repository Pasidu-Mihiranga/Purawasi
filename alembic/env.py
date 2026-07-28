"""Alembic migration environment.

Uses the app's ``DATABASE_URL`` (sync driver) so migrations run against the same
database the app uses. Run with::

    alembic upgrade head
"""

from __future__ import annotations

from sqlalchemy import create_engine

from alembic import context
from src.infrastructure.config import settings


def _sync_url() -> str:
    url = settings.database_url or ""
    if not url:
        raise RuntimeError("DATABASE_URL is not set — cannot run migrations.")
    # Alembic uses a synchronous driver; normalize an async URL if present.
    # The runtime image installs psycopg v3; use its synchronous SQLAlchemy
    # dialect for migrations rather than assuming the uninstalled psycopg2.
    return url.replace("postgresql+asyncpg://", "postgresql+psycopg://", 1).replace(
        "postgresql://", "postgresql+psycopg://", 1
    )


def run_migrations_offline() -> None:
    context.configure(url=_sync_url(), literal_binds=True, dialect_opts={"paramstyle": "named"})
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(_sync_url())
    with engine.connect() as connection:
        context.configure(connection=connection)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
