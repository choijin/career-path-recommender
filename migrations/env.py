"""Run explicit PostgreSQL migrations using the shared connection settings."""

import os
from logging import getLogger
from logging.config import fileConfig
from typing import Any

from alembic import context

from career_recommender.storage.database import create_database_engine
from career_recommender.storage.models import Base

configuration = context.config
if configuration.config_file_name is not None and not getLogger().handlers:
    fileConfig(configuration.config_file_name, disable_existing_loggers=False)

database_url = os.environ.get("DATABASE_URL") or configuration.get_main_option("sqlalchemy.url")


def include_application_object(
    database_object: Any,
    name: str | None,
    object_type: str,
    reflected: bool,
    compare_to: Any,
) -> bool:
    """Leave unrelated tables owned by PostgreSQL extensions or other apps alone."""
    return not (object_type == "table" and reflected and name not in Base.metadata.tables)


def run_migrations_offline() -> None:
    if not database_url:
        raise ValueError("Set DATABASE_URL before running database migrations")
    context.configure(
        url=database_url,
        target_metadata=Base.metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        include_object=include_application_object,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    supplied_connection = configuration.attributes.get("connection")
    if supplied_connection is not None:
        run_with_connection(supplied_connection)
        return
    if not database_url:
        raise ValueError("Set DATABASE_URL before running database migrations")
    engine = create_database_engine(database_url)
    try:
        with engine.connect() as connection:
            run_with_connection(connection)
    finally:
        engine.dispose()


def run_with_connection(connection: Any) -> None:
    context.configure(
        connection=connection,
        target_metadata=Base.metadata,
        compare_type=True,
        compare_server_default=True,
        include_object=include_application_object,
    )
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
