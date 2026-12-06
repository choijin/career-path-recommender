# ADR 0001: Start with offline Greenhouse ingestion

Date: 2026-12-05. Status: accepted for the initial local increment.

## Context

The repository has no existing application. The specification's first task narrows Phase 1 to a
fixture-backed Greenhouse slice, although complete Phase 1 requires three ATS adapters and manual
import. We need a reproducible foundation without cloud spending or live provider credentials.

## Decision

Use Python 3.12.14, uv with a lockfile, PostgreSQL/pgvector in Docker Compose, SQLAlchemy/psycopg,
Alembic, Pydantic, and YAML. Use the standard library for the CLI, HTML normalization, compression,
hashing, and JSON logs. Test with pytest, Ruff, and mypy. Each dependency serves a present requirement;
defer web, cloud, HTTP client, inference, and training packages.

Implement only a synthetic Greenhouse source behind `JobSource`, and content-addressed filesystem
storage behind `ObjectStore`. Keep source lifecycle separate from canonical jobs and record immutable
normalized content versions. Serialize per-board ingestion with PostgreSQL session advisory locks.
Preserve job changes atomically; treat PostgreSQL run status as authoritative over filesystem
manifests. Use real PostgreSQL integration tests in isolated schemas.

## Consequences

The first slice runs without secrets or paid calls and exercises replay and closure safety. Real
coverage remains zero, and Phase 1 remains partial. Local paths are runtime-specific; GCS must add
portable object URIs before cloud execution. Session advisory locks require direct/session-pooled
connections; Supabase transaction pooling needs a compatible lease/locking design before deployment.
No hosted database, API, dashboard, embeddings, recommendation policy, or live adapter is implied.
