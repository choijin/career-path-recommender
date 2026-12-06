"""Run real migrations in a fresh, disposable PostgreSQL schema per test."""

import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, event, inspect, text
from sqlalchemy.schema import CreateSchema, DropSchema

from career_recommender.domain.contracts import SourceConfig
from career_recommender.storage.database import create_database_engine
from career_recommender.storage.objects import LocalObjectStore

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def database_engine() -> Iterator[Engine]:
    database_url = os.environ.get("TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("Set TEST_DATABASE_URL to run PostgreSQL integration tests")

    schema_name = f"test_ingestion_{uuid4().hex}"
    administrative_engine = create_database_engine(database_url)
    isolated_engine = create_database_engine(database_url)

    @event.listens_for(isolated_engine, "do_connect")
    def use_test_schema(
        dialect: Any,
        connection_record: Any,
        connection_arguments: list[Any],
        connection_parameters: dict[str, Any],
    ) -> None:
        # The generated name contains only a fixed prefix and UUID hex digits.
        connection_parameters["options"] = f"-c timezone=UTC -c search_path={schema_name},public"

    schema_created = False
    try:
        with administrative_engine.begin() as connection:
            connection.execute(CreateSchema(schema_name))
        schema_created = True
        with isolated_engine.begin() as connection:
            # Hide a pre-existing public.alembic_version while bootstrapping the
            # empty test schema. Otherwise Alembic could mistake the application
            # schema's revision for this test's revision and skip its migration.
            connection.execute(text(f'SET LOCAL search_path TO "{schema_name}"'))
            migration_configuration = Config(str(REPOSITORY_ROOT / "alembic.ini"))
            migration_configuration.attributes["connection"] = connection
            command.upgrade(migration_configuration, "head")
            assert set(inspect(connection).get_table_names(schema=schema_name)) == {
                "alembic_version",
                "sources",
                "source_runs",
                "jobs",
                "job_sources",
                "job_versions",
            }
        yield isolated_engine
    finally:
        isolated_engine.dispose()
        try:
            if schema_created:
                with administrative_engine.begin() as connection:
                    connection.execute(DropSchema(schema_name, cascade=True))
        finally:
            administrative_engine.dispose()


@pytest.fixture
def source_config() -> SourceConfig:
    return SourceConfig(
        provider="greenhouse",
        board_id="synthetic_example_fixture",
        employer="Synthetic Example Employer",
        config_version="synthetic-v1",
        is_fixture=True,
        fixture_path=REPOSITORY_ROOT / "tests/fixtures/greenhouse/complete.json",
        career_url="https://careers.synthetic-example.invalid",
        verification_notes="Synthetic test board; no live employer coverage.",
    )


@pytest.fixture
def object_store(tmp_path: Path) -> LocalObjectStore:
    return LocalObjectStore(tmp_path / "objects")
