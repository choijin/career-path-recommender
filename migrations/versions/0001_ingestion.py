"""Create ingestion records and enable pgvector for later feature phases.

Revision ID: 0001_ingestion
Revises:
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001_ingestion"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public")
    op.create_table(
        "sources",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("provider", sa.String(50), nullable=False),
        sa.Column("board_id", sa.String(200), nullable=False),
        sa.Column("employer", sa.String(300), nullable=False),
        sa.Column("config_version", sa.String(100), nullable=False),
        sa.Column("is_fixture", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_sources"),
        sa.UniqueConstraint("provider", "board_id", name="uq_sources_provider_board_id"),
        sa.CheckConstraint("length(trim(provider)) > 0", name="ck_sources_provider_nonempty"),
        sa.CheckConstraint("length(trim(board_id)) > 0", name="ck_sources_board_id_nonempty"),
        sa.CheckConstraint("length(trim(employer)) > 0", name="ck_sources_employer_nonempty"),
        sa.CheckConstraint(
            "length(trim(config_version)) > 0", name="ck_sources_config_version_nonempty"
        ),
    )
    op.create_table(
        "source_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("config_version", sa.String(100), nullable=False),
        sa.Column("status", sa.String(20), server_default="started", nullable=False),
        sa.Column("complete", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("raw_object_uri", sa.Text(), nullable=True),
        sa.Column("manifest_uri", sa.Text(), nullable=True),
        sa.Column(
            "started_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "counts", postgresql.JSONB(), server_default=sa.text("'{}'::jsonb"), nullable=False
        ),
        sa.Column("error_category", sa.String(100), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_source_runs"),
        sa.ForeignKeyConstraint(
            ["source_id"],
            ["sources.id"],
            name="fk_source_runs_source_id_sources",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(
            "status IN ('started', 'partial', 'succeeded', 'failed')",
            name="ck_source_runs_valid_status",
        ),
        sa.CheckConstraint(
            "finished_at IS NULL OR finished_at >= started_at",
            name="ck_source_runs_timestamp_order",
        ),
        sa.CheckConstraint("jsonb_typeof(counts) = 'object'", name="ck_source_runs_counts_object"),
        sa.CheckConstraint(
            "length(trim(config_version)) > 0", name="ck_source_runs_config_version_nonempty"
        ),
    )
    op.create_index("ix_source_runs_source_started_at", "source_runs", ["source_id", "started_at"])
    op.create_table(
        "jobs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("company", sa.Text(), nullable=False),
        sa.Column("apply_url", sa.Text(), nullable=False),
        sa.Column(
            "locations", postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False
        ),
        sa.Column("description_text", sa.Text(), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("source_updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column(
            "first_seen_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "last_seen_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("status", sa.String(20), server_default="active", nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_jobs"),
        sa.CheckConstraint("length(trim(title)) > 0", name="ck_jobs_title_nonempty"),
        sa.CheckConstraint("length(trim(company)) > 0", name="ck_jobs_company_nonempty"),
        sa.CheckConstraint("length(trim(apply_url)) > 0", name="ck_jobs_apply_url_nonempty"),
        sa.CheckConstraint("content_hash ~ '^[0-9a-f]{64}$'", name="ck_jobs_content_hash_sha256"),
        sa.CheckConstraint("jsonb_typeof(locations) = 'array'", name="ck_jobs_locations_array"),
        sa.CheckConstraint(
            "status IN ('active', 'closed', 'unknown')", name="ck_jobs_valid_status"
        ),
        sa.CheckConstraint("last_seen_at >= first_seen_at", name="ck_jobs_timestamp_order"),
    )
    op.create_index("ix_jobs_status_last_seen_at", "jobs", ["status", "last_seen_at"])
    op.create_table(
        "job_sources",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("external_job_id", sa.String(200), nullable=False),
        sa.Column("job_id", sa.Uuid(), nullable=False),
        sa.Column(
            "first_seen_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "last_seen_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("missing_snapshots", sa.Integer(), server_default="0", nullable=False),
        sa.Column("status", sa.String(20), server_default="active", nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_job_sources"),
        sa.ForeignKeyConstraint(
            ["source_id"],
            ["sources.id"],
            name="fk_job_sources_source_id_sources",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["job_id"], ["jobs.id"], name="fk_job_sources_job_id_jobs", ondelete="RESTRICT"
        ),
        sa.UniqueConstraint(
            "source_id", "external_job_id", name="uq_job_sources_source_external_id"
        ),
        sa.CheckConstraint(
            "length(trim(external_job_id)) > 0", name="ck_job_sources_external_job_id_nonempty"
        ),
        sa.CheckConstraint(
            "missing_snapshots >= 0", name="ck_job_sources_missing_snapshots_nonnegative"
        ),
        sa.CheckConstraint(
            "status IN ('active', 'closed', 'unknown')", name="ck_job_sources_valid_status"
        ),
        sa.CheckConstraint("last_seen_at >= first_seen_at", name="ck_job_sources_timestamp_order"),
    )
    op.create_index("ix_job_sources_job_id", "job_sources", ["job_id"])
    op.create_index("ix_job_sources_source_status", "job_sources", ["source_id", "status"])
    op.create_table(
        "job_versions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("job_id", sa.Uuid(), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("content", postgresql.JSONB(), nullable=False),
        sa.Column("raw_object_uri", sa.Text(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id", name="pk_job_versions"),
        sa.ForeignKeyConstraint(
            ["job_id"], ["jobs.id"], name="fk_job_versions_job_id_jobs", ondelete="RESTRICT"
        ),
        sa.UniqueConstraint("job_id", "content_hash", name="uq_job_versions_job_content_hash"),
        sa.CheckConstraint(
            "content_hash ~ '^[0-9a-f]{64}$'", name="ck_job_versions_content_hash_sha256"
        ),
        sa.CheckConstraint(
            "jsonb_typeof(content) = 'object'", name="ck_job_versions_content_object"
        ),
        sa.CheckConstraint(
            "length(trim(raw_object_uri)) > 0", name="ck_job_versions_raw_uri_nonempty"
        ),
    )
    op.create_index("ix_job_versions_job_created_at", "job_versions", ["job_id", "created_at"])


def downgrade() -> None:
    op.drop_table("job_versions")
    op.drop_table("job_sources")
    op.drop_table("jobs")
    op.drop_table("source_runs")
    op.drop_table("sources")
    # pgvector can be shared with other schemas; retain the extension on rollback.
