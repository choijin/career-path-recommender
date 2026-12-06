"""Validate the small amount of configuration needed by this offline slice."""

import os
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.engine import make_url

from career_recommender.domain.contracts import SourceConfig

DEFAULT_DATABASE_URL = (
    "postgresql+psycopg://career_local:career_local@localhost:54329/career_recommender"
)


class PipelineConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1] = 1
    closure_after_complete_misses: int = Field(default=2, ge=2)
    max_response_bytes: int = Field(default=5_000_000, gt=0, le=50_000_000)


class SourceSettings(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1] = 1
    sources: list[SourceConfig]


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)

    app_env: Literal["local", "test"] = "local"
    database_url: str = Field(default=DEFAULT_DATABASE_URL, repr=False)
    object_store_path: Path = Path("data/objects")
    pipeline_config: Path = Path("config/pipeline.yaml")
    sources_config: Path = Path("config/sources.example.yaml")

    @field_validator("database_url")
    @classmethod
    def require_postgres(cls, value: str) -> str:
        try:
            database_url = make_url(value)
        except Exception:
            raise ValueError("DATABASE_URL must be a valid PostgreSQL URL") from None
        if database_url.drivername == "postgresql":
            database_url = database_url.set(drivername="postgresql+psycopg")
        if database_url.drivername != "postgresql+psycopg":
            raise ValueError("DATABASE_URL must use postgresql+psycopg")
        return database_url.render_as_string(hide_password=False)

    @classmethod
    def from_environment(cls) -> "Settings":
        environment_names = {
            "APP_ENV": "app_env",
            "DATABASE_URL": "database_url",
            "OBJECT_STORE_PATH": "object_store_path",
            "PIPELINE_CONFIG": "pipeline_config",
            "SOURCES_CONFIG": "sources_config",
        }
        return cls.model_validate(
            {
                field: os.environ[name]
                for name, field in environment_names.items()
                if name in os.environ
            }
        )


def load_pipeline_config(path: Path) -> PipelineConfig:
    return PipelineConfig.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


def load_sources(path: Path) -> list[SourceConfig]:
    settings = SourceSettings.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
    source_keys = [(source.provider, source.board_id) for source in settings.sources]
    if len(source_keys) != len(set(source_keys)):
        raise ValueError("Each provider and board_id pair must be unique")
    if any(not source.is_fixture for source in settings.sources):
        raise ValueError("Live sources are unavailable in this fixture-only implementation")
    return [source for source in settings.sources if source.enabled]
