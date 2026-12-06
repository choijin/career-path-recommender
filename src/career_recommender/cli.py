"""Local operator commands; no paid providers or network source adapters."""

import argparse
import json
import logging
from pathlib import Path

from alembic import command
from alembic.config import Config
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from career_recommender.config import Settings, load_pipeline_config, load_sources
from career_recommender.ingestion.service import ingest_board
from career_recommender.sources.factory import create_fixture_source
from career_recommender.storage.database import create_database_engine
from career_recommender.storage.models import Job, JobVersion, SourceRun
from career_recommender.storage.objects import LocalObjectStore


def main() -> int:
    parser = argparse.ArgumentParser(description="Offline career recommender ingestion slice")
    parser.add_argument("command", choices=["check-config", "db-migrate", "ingest", "status"])
    parser.add_argument("--sources", type=Path, help="Source YAML; defaults to SOURCES_CONFIG")
    arguments = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    try:
        settings = Settings.from_environment()
        pipeline = load_pipeline_config(settings.pipeline_config)
        sources = load_sources(arguments.sources or settings.sources_config)
        if arguments.command == "check-config":
            print(
                json.dumps(
                    {
                        "app_env": settings.app_env,
                        "enabled_fixture_boards": len(sources),
                        "live_sources_enabled": False,
                    }
                )
            )
            return 0
        engine = create_database_engine(settings.database_url)
        try:
            if arguments.command == "db-migrate":
                migration_config = Config("alembic.ini")
                with engine.begin() as connection:
                    migration_config.attributes["connection"] = connection
                    command.upgrade(migration_config, "head")
                print(json.dumps({"event": "database_migrated", "revision": "head"}))
                return 0
            if arguments.command == "status":
                with Session(engine) as session:
                    counts = {
                        name: session.scalar(select(func.count()).select_from(model))
                        for name, model in [
                            ("jobs", Job),
                            ("job_versions", JobVersion),
                            ("source_runs", SourceRun),
                        ]
                    }
                    print(json.dumps(counts))
                return 0
            failed = False
            object_store = LocalObjectStore(settings.object_store_path)
            for source in sources:
                adapter = create_fixture_source(source, pipeline.max_response_bytes)
                summary = ingest_board(
                    engine,
                    object_store,
                    source,
                    adapter,
                    closure_after_complete_misses=pipeline.closure_after_complete_misses,
                )
                failed |= summary.status != "succeeded"
            return 1 if failed else 0
        finally:
            engine.dispose()
    except (OSError, ValueError, RuntimeError, ValidationError, SQLAlchemyError) as error:
        # Avoid logging validation inputs, connection URLs, or source payloads.
        print(
            json.dumps(
                {
                    "event": "command_failed",
                    "error_category": type(error).__name__,
                    "help": "Check configuration and local database; see README.md.",
                }
            )
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
