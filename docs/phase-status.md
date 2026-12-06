# Phase acceptance

Verification date: 2026-12-05. Results below describe local checks; a configured GitHub workflow
does not imply a completed remote CI run.

## Phase 0

**Complete for the local foundation.** All Phase 0 criteria below were verified locally.

| Criterion | Status and evidence |
| --- | --- |
| Reproducible local scaffold | Python 3.12.14, `uv.lock`, frozen bootstrap, modular `src/` layout |
| Validated configuration | Environment and versioned pipeline/source YAML; live source configuration rejected |
| PostgreSQL and pgvector | Actual initial Alembic migration applied to local PostgreSQL; integration verifies extension and schema |
| Secret-free automated checks | Ruff formatting/lint, strict source mypy, offline unit tests; PostgreSQL integration suite |
| Synthetic profile only | Labeled example profile and fixtures; private/config/raw/export paths ignored |
| Docker workflow | Persistent local DB and non-root batch image; verification results recorded below |

Prerequisites discovered: uv, Python, and Docker were installed. Docker Desktop was initially
stopped and was started for local verification. Package downloads required network access; no API
credentials, employer accounts, paid inference, or cloud resources were required. The uv container
registry denied access during the first build, so the build installs the same pinned uv from PyPI.

## Minimal Phase 1 slice

**Complete for the explicitly requested Greenhouse slice.** The full Phase 1 remains partial.

| Criterion | Implementation and verification |
| --- | --- |
| Fixture-backed Greenhouse | Explicitly synthetic board, bounded local reads, validated envelope and records |
| Normalization | Readable plain text, normalized URLs/whitespace, UTC source update date, unknown publication date |
| Stable keys and replay | Unique source keys; stable UUIDs/first-seen time; unchanged content reuses job versions and raw blobs |
| Changed content | Immutable normalized version added only for changed canonical content |
| Safe lifecycle | Two complete successful misses close; partial/failed/malformed snapshots never advance misses; reopening resets counter |
| Raw audit trail | SHA256-addressed deterministic gzip, per-run manifest, source config version, preserved original payload |
| Atomic updates and logs | Serialized board processing; transactional job/lifecycle/version/run changes; rollback tests and JSON run counts |

**Full Phase 1 is incomplete by design.** Remaining: Lever and Ashby adapters, manual import,
verified live employer boards and target coverage report, approved HTTP behavior with timeouts,
retries/host validation/response limits, conservative cross-source deduplication, broader source
metrics and alerting. No real employer coverage has been claimed.

## Local check results

- Clean project copy with no virtual environment: frozen bootstrap and configuration check passed;
  all 57 unit tests passed there as well.
- `make test`: formatting, Ruff lint, strict source mypy, and **57 unit tests passed**.
- `make test-integration`: **15 PostgreSQL tests passed**, including actual migrations,
  pgvector operations, model/migration consistency, lifecycle rules, and rollback.
- `make demo`: first ingestion added two jobs; replay added none. Verified totals:
  **2 jobs, 2 content versions, 2 source runs**.
- `make docker-demo`: the non-root batch container migrated and replayed successfully against
  the same synthetic database. Jobs/versions remained at **2/2**, with four total run records.
- Native Apple Silicon image build passed. Python and pgvector image digests are pinned;
  Linux/amd64 image building is configured in CI but has not been observed on GitHub yet.
- Workflow YAML and documentation links validated; `git diff --check` passed.

The database and raw storage remain local. No cloud resources were provisioned, no live source
adapter was enabled, and no paid inference was used. The initial test-isolation check exposed a
PostgreSQL search-path fallback to the public Alembic revision; the fixture now hides `public`
during migration and asserts its own tables exist. Only synthetic rows created during that check
were removed before the clean demo.

## Later prerequisites

Live acquisition requires official interface/terms verification and real employer board IDs.
Jev requires account/access/response/retention/billing verification and explicit activation;
embeddings require a checked license and pinned model revision. Cloud deployment needs an approved
GCP project, billing, region, hosted PostgreSQL, owner authentication, CI identity, and secrets.
These do not block the offline slice. No later phase has begun.
