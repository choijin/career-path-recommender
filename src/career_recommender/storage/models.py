"""Persistence contracts for source ingestion and immutable job versions."""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utc_now() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "pk": "pk_%(table_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
        }
    )


class Source(Base):
    __tablename__ = "sources"
    __table_args__ = (
        UniqueConstraint("provider", "board_id", name="uq_sources_provider_board_id"),
        CheckConstraint("length(trim(provider)) > 0", name="ck_sources_provider_nonempty"),
        CheckConstraint("length(trim(board_id)) > 0", name="ck_sources_board_id_nonempty"),
        CheckConstraint("length(trim(employer)) > 0", name="ck_sources_employer_nonempty"),
        CheckConstraint(
            "length(trim(config_version)) > 0", name="ck_sources_config_version_nonempty"
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    provider: Mapped[str] = mapped_column(String(50))
    board_id: Mapped[str] = mapped_column(String(200))
    employer: Mapped[str] = mapped_column(String(300))
    config_version: Mapped[str] = mapped_column(String(100))
    is_fixture: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))


class SourceRun(Base):
    __tablename__ = "source_runs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('started', 'partial', 'succeeded', 'failed')",
            name="ck_source_runs_valid_status",
        ),
        CheckConstraint(
            "finished_at IS NULL OR finished_at >= started_at",
            name="ck_source_runs_timestamp_order",
        ),
        CheckConstraint("jsonb_typeof(counts) = 'object'", name="ck_source_runs_counts_object"),
        CheckConstraint(
            "length(trim(config_version)) > 0", name="ck_source_runs_config_version_nonempty"
        ),
        Index("ix_source_runs_source_started_at", "source_id", "started_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    source_id: Mapped[UUID] = mapped_column(ForeignKey("sources.id", ondelete="RESTRICT"))
    config_version: Mapped[str] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(20), default="started", server_default="started")
    complete: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    raw_object_uri: Mapped[str | None] = mapped_column(Text)
    manifest_uri: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now()
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    counts: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, server_default=text("'{}'::jsonb")
    )
    error_category: Mapped[str | None] = mapped_column(String(100))


class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = (
        CheckConstraint("length(trim(title)) > 0", name="ck_jobs_title_nonempty"),
        CheckConstraint("length(trim(company)) > 0", name="ck_jobs_company_nonempty"),
        CheckConstraint("length(trim(apply_url)) > 0", name="ck_jobs_apply_url_nonempty"),
        CheckConstraint("content_hash ~ '^[0-9a-f]{64}$'", name="ck_jobs_content_hash_sha256"),
        CheckConstraint("jsonb_typeof(locations) = 'array'", name="ck_jobs_locations_array"),
        CheckConstraint("status IN ('active', 'closed', 'unknown')", name="ck_jobs_valid_status"),
        CheckConstraint("last_seen_at >= first_seen_at", name="ck_jobs_timestamp_order"),
        Index("ix_jobs_status_last_seen_at", "status", "last_seen_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    title: Mapped[str] = mapped_column(Text)
    company: Mapped[str] = mapped_column(Text)
    apply_url: Mapped[str] = mapped_column(Text)
    locations: Mapped[list[str]] = mapped_column(
        JSONB, default=list, server_default=text("'[]'::jsonb")
    )
    description_text: Mapped[str] = mapped_column(Text)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    source_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    content_hash: Mapped[str] = mapped_column(String(64))
    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now()
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now()
    )
    status: Mapped[str] = mapped_column(String(20), default="active", server_default="active")


class JobSource(Base):
    __tablename__ = "job_sources"
    __table_args__ = (
        UniqueConstraint("source_id", "external_job_id", name="uq_job_sources_source_external_id"),
        CheckConstraint(
            "length(trim(external_job_id)) > 0", name="ck_job_sources_external_job_id_nonempty"
        ),
        CheckConstraint(
            "missing_snapshots >= 0", name="ck_job_sources_missing_snapshots_nonnegative"
        ),
        CheckConstraint(
            "status IN ('active', 'closed', 'unknown')", name="ck_job_sources_valid_status"
        ),
        CheckConstraint("last_seen_at >= first_seen_at", name="ck_job_sources_timestamp_order"),
        Index("ix_job_sources_job_id", "job_id"),
        Index("ix_job_sources_source_status", "source_id", "status"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    source_id: Mapped[UUID] = mapped_column(ForeignKey("sources.id", ondelete="RESTRICT"))
    external_job_id: Mapped[str] = mapped_column(String(200))
    job_id: Mapped[UUID] = mapped_column(ForeignKey("jobs.id", ondelete="RESTRICT"))
    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now()
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now()
    )
    missing_snapshots: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    status: Mapped[str] = mapped_column(String(20), default="active", server_default="active")


class JobVersion(Base):
    __tablename__ = "job_versions"
    __table_args__ = (
        UniqueConstraint("job_id", "content_hash", name="uq_job_versions_job_content_hash"),
        CheckConstraint(
            "content_hash ~ '^[0-9a-f]{64}$'", name="ck_job_versions_content_hash_sha256"
        ),
        CheckConstraint("jsonb_typeof(content) = 'object'", name="ck_job_versions_content_object"),
        CheckConstraint(
            "length(trim(raw_object_uri)) > 0", name="ck_job_versions_raw_uri_nonempty"
        ),
        Index("ix_job_versions_job_created_at", "job_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    job_id: Mapped[UUID] = mapped_column(ForeignKey("jobs.id", ondelete="RESTRICT"))
    content_hash: Mapped[str] = mapped_column(String(64))
    content: Mapped[dict[str, Any]] = mapped_column(JSONB)
    raw_object_uri: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now()
    )
