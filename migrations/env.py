"""Run the PostgreSQL migration stream through the configured SQLAlchemy URL."""

import os

from alembic import context
from sqlalchemy import create_engine, make_url
from sqlalchemy.pool import NullPool

from app import models

config = context.config
target_metadata = models.Base.metadata


def migration_url():
    value = os.environ.get("DATABASE_URL")
    if not value:
        raise RuntimeError("Set DATABASE_URL to a postgresql+psycopg URL.")
    url = make_url(value)
    if url.drivername != "postgresql+psycopg":
        raise RuntimeError("Alembic manages PostgreSQL. Use postgresql+psycopg.")
    return url


def run_on_connection(connection):
    if connection.dialect.name != "postgresql":
        raise RuntimeError("Alembic manages PostgreSQL databases only.")
    context.configure(connection=connection, target_metadata=target_metadata, compare_server_default=True)
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    context.configure(
        url=migration_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()
else:
    connection = config.attributes.get("connection")
    if connection is not None:
        run_on_connection(connection)
    else:
        engine = create_engine(migration_url(), poolclass=NullPool)
        with engine.connect() as connection:
            run_on_connection(connection)
