---
name: change-database
description: Change PostgreSQL schema or persistence contracts using explicit Alembic migrations and isolated integration tests.
---

# Change the database

Read specification section 7, existing SQLAlchemy models, migration history, and integration setup.
Identify affected invariants and callers before choosing columns, constraints, and indexes.

Create a new explicit Alembic revision for schema evolution; do not rewrite applied migrations or
use `metadata.create_all` as a migration substitute. Keep model definitions and migrations aligned.
Prefer compatible expand/contract changes. Flag destructive operations before executing them and
obtain approval when they affect retained data. Do not execute production migrations as part of a
local implementation task.

Preserve source identity, UTC timestamps, foreign keys, unknown states, immutable content versions,
and transactional run updates. Add database constraints for invariants that must survive callers
other than Python. Consider existing data when adding non-null or unique constraints.

Use the integration fixture's isolated schemas and actual migration path. During initial schema
migration, hide public schema fallback so public.alembic_version cannot falsely mark a test schema
as migrated. Assert the tables were created in the test schema. Never drop the public schema or
reset shared data to make a test pass.

Run model/migration consistency checks and relevant persistence tests, including rollback or upgrade
behavior affected by the change. Document migration order and compatibility limits. Session
advisory locks require session-affine connections; verify pooling compatibility before hosted use.
