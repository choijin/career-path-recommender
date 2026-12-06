"""Small contracts shared by source adapters and the ingestion service."""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, Protocol

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    field_validator,
    model_validator,
)


class SourceConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)

    provider: Literal["greenhouse", "lever"]
    board_id: str = Field(min_length=1, pattern=r"^[a-zA-Z0-9_-]+$")
    employer: str = Field(min_length=1)
    config_version: str = Field(min_length=1)
    is_fixture: bool = True
    fixture_path: Path
    # Lever arrays carry no board total. This declares fixture capture completeness only.
    fixture_is_complete: bool = False
    enabled: bool = True
    career_url: HttpUrl
    verification_notes: str = Field(min_length=1)


class SourceJob(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)

    external_job_id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    company: str = Field(min_length=1)
    apply_url: str
    locations: list[str] = Field(default_factory=list)
    description_text: str = Field(min_length=1)
    published_at: AwareDatetime | None = None
    source_updated_at: AwareDatetime | None = None
    provenance: dict[str, Any] = Field(default_factory=dict)
    original_fields: dict[str, Any] = Field(default_factory=dict)

    @field_validator("apply_url")
    @classmethod
    def validate_apply_url(cls, value: str) -> str:
        url = HttpUrl(value)
        if url.username is not None or url.password is not None:
            raise ValueError("Application URLs must not contain credentials")
        return str(url)

    @field_validator("published_at", "source_updated_at")
    @classmethod
    def normalize_timestamp(cls, value: datetime | None) -> datetime | None:
        return value.astimezone(UTC) if value is not None else None

    def canonical_content(self) -> dict[str, Any]:
        """Only meaningful content changes should request later feature enrichment."""
        return self.model_dump(
            mode="json", exclude={"original_fields", "source_updated_at", "provenance"}
        )

    @property
    def content_hash(self) -> str:
        content_bytes = json.dumps(
            self.canonical_content(), sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8")
        return hashlib.sha256(content_bytes).hexdigest()


class FetchResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    records: list[SourceJob] = Field(default_factory=list)
    raw_payload: bytes | None = None
    fetched_at: AwareDatetime
    status: Literal["succeeded", "partial", "failed"]
    complete: bool = False
    error_category: str | None = None
    invalid_count: int = Field(default=0, ge=0)
    duplicate_count: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def validate_snapshot_consistency(self) -> "FetchResult":
        if self.complete != (self.status == "succeeded"):
            raise ValueError("Only a successful complete snapshot may have complete=True")
        if self.complete and (self.invalid_count or self.duplicate_count):
            raise ValueError("Invalid or duplicate records make a snapshot incomplete")
        if self.status != "failed" and self.raw_payload is None:
            raise ValueError("Successful or partial snapshots require a raw payload")
        if self.status == "failed" and self.records:
            raise ValueError("Failed snapshots must not provide usable records")
        source_keys = [record.external_job_id for record in self.records]
        if len(source_keys) != len(set(source_keys)):
            raise ValueError("Normalized source keys must be unique")
        return self


class JobSource(Protocol):
    def fetch_board(self, source_config: SourceConfig) -> FetchResult:
        """Fetch an authoritative board snapshot or explicitly report incomplete data."""
        ...
